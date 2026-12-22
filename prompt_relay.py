import logging
import math
import torch

import comfy.model_prefetch

log = logging.getLogger(__name__)


DEFAULT_TEXT_CONTEXT_TOKENS = 1024
PROMPT_RELAY_SOFT_MAX_ELEMENTS = 120_000_000
PROMPT_RELAY_HARD_MAX_ELEMENTS = 200_000_000
PROMPT_RELAY_SOFT_MAX_WORKING_MIB = 320
PROMPT_RELAY_HARD_MAX_WORKING_MIB = 384
PROMPT_RELAY_SCALED_SOFT_MAX_ELEMENTS = 100_000_000
PROMPT_RELAY_SCALED_HARD_MAX_ELEMENTS = 120_000_000
PROMPT_RELAY_SCALED_SOFT_MAX_WORKING_MIB = 256
PROMPT_RELAY_SCALED_HARD_MAX_WORKING_MIB = 320
PROMPT_RELAY_ESTIMATED_ELEMENT_BYTES = 2
PROMPT_RELAY_WORKING_SET_FACTOR = 1.5


def estimate_penalty_matrix(query_tokens: int, key_tokens: int, label: str) -> dict:
    query_tokens = max(0, int(query_tokens))
    key_tokens = max(0, int(key_tokens))
    elements = query_tokens * key_tokens
    cache_mib = (elements * PROMPT_RELAY_ESTIMATED_ELEMENT_BYTES) / (1024 * 1024)
    working_mib = cache_mib * PROMPT_RELAY_WORKING_SET_FACTOR
    return {
        "label": label,
        "query_tokens": query_tokens,
        "key_tokens": key_tokens,
        "elements": elements,
        "cache_mib": cache_mib,
        "working_mib": working_mib,
    }


def describe_penalty_matrix(analysis: dict) -> str:
    return (
        f"{analysis['label']}={analysis['query_tokens']}x{analysis['key_tokens']} "
        f"({analysis['elements']:,} elements, ~{analysis['cache_mib']:.0f} MiB cache / "
        f"~{analysis['working_mib']:.0f} MiB working set)"
    )


def get_penalty_matrix_budget(label: str) -> dict:
    scaled = "scaled" in str(label).lower()
    if scaled:
        return {
            "soft_elements": PROMPT_RELAY_SCALED_SOFT_MAX_ELEMENTS,
            "hard_elements": PROMPT_RELAY_SCALED_HARD_MAX_ELEMENTS,
            "soft_working_mib": PROMPT_RELAY_SCALED_SOFT_MAX_WORKING_MIB,
            "hard_working_mib": PROMPT_RELAY_SCALED_HARD_MAX_WORKING_MIB,
        }

    return {
        "soft_elements": PROMPT_RELAY_SOFT_MAX_ELEMENTS,
        "hard_elements": PROMPT_RELAY_HARD_MAX_ELEMENTS,
        "soft_working_mib": PROMPT_RELAY_SOFT_MAX_WORKING_MIB,
        "hard_working_mib": PROMPT_RELAY_HARD_MAX_WORKING_MIB,
    }


def get_penalty_matrix_remediation(label: str) -> str:
    advice = [
        "Reduce duration_frames",
        "lower custom_width/custom_height",
        "shorten the shot",
    ]
    if "audio" in str(label).lower():
        advice.append("disconnect/disable the audio VAE-custom audio path if audio latents are not required")
    return ", ".join(advice[:-1]) + f", or {advice[-1]}."


def enforce_penalty_matrix_budget(label: str, query_tokens: int, key_tokens: int) -> dict:
    analysis = estimate_penalty_matrix(query_tokens, key_tokens, label)
    budget = get_penalty_matrix_budget(label)
    over_hard_limit = (
        analysis["elements"] > budget["hard_elements"]
        or analysis["working_mib"] > budget["hard_working_mib"]
    )
    if over_hard_limit:
        raise ValueError(
            "PromptRelay safety check blocked "
            f"{describe_penalty_matrix(analysis)}. "
            f"{get_penalty_matrix_remediation(label)}"
        )

    over_soft_limit = (
        analysis["elements"] > budget["soft_elements"]
        or analysis["working_mib"] > budget["soft_working_mib"]
    )
    if over_soft_limit:
        log.warning("[PromptRelay] Large penalty matrix predicted: %s", describe_penalty_matrix(analysis))

    return analysis


def build_temporal_cost(q_token_idx, Lq, Lk, device, dtype, tokens_per_frame):
    """Gaussian penalty matrix [Lq, Lk] for video cross-attention (integer frame indexing)."""
    offset = torch.zeros(Lq, Lk, device=device, dtype=dtype)
    query_frames = torch.arange(Lq, device=device, dtype=torch.long) // tokens_per_frame

    for seg in q_token_idx:
        local = seg["local_token_idx"].to(device=device)
        d = (query_frames.float()[:, None] - seg["midpoint"]).abs()
        strength = seg.get("strength", 1.0)
        cost = strength * (torch.relu(d - seg["window"]) ** 2) / (2 * seg["sigma"] ** 2)
        offset[:, local] = cost.to(offset.dtype)

    return offset


def build_temporal_cost_scaled(q_token_idx, Lq, Lk, device, dtype, latent_frames):
    """Penalty matrix for queries that don't map to integer frames (e.g. LTXAV audio tokens)."""
    offset = torch.zeros(Lq, Lk, device=device, dtype=dtype)
    query_frames = torch.arange(Lq, device=device, dtype=torch.float32) * latent_frames / Lq

    for seg in q_token_idx:
        local = seg["local_token_idx"].to(device=device)
        d = (query_frames[:, None] - seg["midpoint"]).abs()
        sigma_a = seg.get("sigma_audio", seg["sigma"])
        window_a = seg.get("window_audio", seg["window"])
        strength_a = seg.get("strength_audio", 1.0)
        cost = strength_a * (torch.relu(d - window_a) ** 2) / (2 * sigma_a ** 2)
        offset[:, local] = cost.to(offset.dtype)

    return offset


def create_mask_fn(q_token_idx, fallback_tokens_per_frame, latent_frames, cache):
    """Closure: mask_fn(q, k, transformer_options) -> additive mask or None.

    Penalty matrices are kept in `cache`, which the caller empties when a sampling run ends.
    """
    max_token_idx = max(int(seg["local_token_idx"].max().item()) for seg in q_token_idx) + 1

    def mask_fn(q, k, transformer_options):
        Lq, Lk = q.shape[1], k.shape[1]

        # Only apply on conditional pass — not unconditional (negative prompt)
        cond_or_uncond = transformer_options.get("cond_or_uncond", [])
        if 1 in cond_or_uncond and 0 not in cond_or_uncond:
            return None

        grid_sizes = transformer_options.get("grid_sizes", None)
        video_tpf = int(grid_sizes[1]) * int(grid_sizes[2]) if grid_sizes is not None else fallback_tokens_per_frame
        video_lq = latent_frames * video_tpf

        if Lk < max_token_idx:
            return None

        # LTX appends guide frames after the generated ones; they get no penalty and must not stretch the time axis
        has_guide_tokens = grid_sizes is not None and int(grid_sizes[0]) > latent_frames and Lq == int(grid_sizes[0]) * video_tpf
        mode = "video" if Lq == video_lq else "video/scaled-padded" if has_guide_tokens else "scaled"

        key = (Lq, Lk, mode, q.device)
        if key not in cache:
            analysis = enforce_penalty_matrix_budget(mode, Lq, Lk)
            # The cached mask outlives this forward pass, so it must not come from the memory compiler's allocation graph
            with comfy.model_prefetch.pause_malloc_graph():
                if mode == "scaled":
                    cost = build_temporal_cost_scaled(q_token_idx, Lq, Lk, q.device, q.dtype, latent_frames)
                else:
                    cost = build_temporal_cost(q_token_idx, Lq, Lk, q.device, q.dtype, video_tpf)
                    cost[video_lq:] = 0
                log.info(
                    "[PromptRelay] Built penalty matrix (%s): Lq=%d, Lk=%d, nonzero=%d/%d | ~%.0f MiB cache / ~%.0f MiB working set",
                    mode, Lq, Lk, (cost > 0).sum().item(), cost.numel(), analysis["cache_mib"], analysis["working_mib"],
                )
                cache[key] = -cost

        return cache[key].to(q.dtype)

    return mask_fn


def split_local_prompts(local_prompts: str) -> list[str]:
    return [prompt.strip() for prompt in local_prompts.split("|")]


def join_local_prompts(prompts) -> str:
    # "|" separates the segments, so a pipe inside one prompt would split it in two
    return " | ".join(str(prompt).replace("|", "/") for prompt in prompts)


def build_segments(token_ranges, segment_lengths, epsilon=1e-3, relay_options=None):
    """Per-segment metadata for the temporal penalty.

    relay_options (optional dict) overrides per-stream knobs:
        video_strength, video_window_scale,
        audio_epsilon, audio_strength, audio_window_scale
    Audio knobs only affect architectures whose cross-attention takes the scaled
    (non-integer-frame) path — currently LTX audio_attn2.
    """
    # Paper uses constant sigma = 1/ln(1/epsilon) regardless of segment length
    sigma = 1.0 / math.log(1.0 / epsilon) if 0 < epsilon < 1 else 0.1448

    opts = relay_options or {}
    v_strength = opts.get("video_strength", 1.0)
    v_window_scale = opts.get("video_window_scale", 1.0)
    a_epsilon = opts.get("audio_epsilon")
    a_strength = opts.get("audio_strength", 1.0)
    a_window_scale = opts.get("audio_window_scale", 1.0)

    if a_epsilon is not None and 0 < a_epsilon < 1:
        sigma_audio = 1.0 / math.log(1.0 / a_epsilon)
    else:
        sigma_audio = sigma

    if relay_options:
        log.info(
            "[PromptRelay] Advanced options active — video: strength=%.3f window_scale=%.3f | "
            "audio: epsilon=%s strength=%.3f window_scale=%.3f",
            v_strength, v_window_scale,
            f"{a_epsilon:.4f}" if a_epsilon is not None else "inherit",
            a_strength, a_window_scale,
        )

    q_token_idx = []
    frame_cursor = 0

    for (tok_start, tok_end), L in zip(token_ranges, segment_lengths):
        if L <= 0:
            frame_cursor += L
            continue
        midpoint = (2 * frame_cursor + L) // 2
        base_window = max(L // 2 - 2, 0)
        q_token_idx.append({
            "local_token_idx": torch.arange(tok_start, tok_end),
            "midpoint": midpoint,
            "window": max(base_window * v_window_scale, 0.0),
            "sigma": sigma,
            "strength": v_strength,
            "window_audio": max(base_window * a_window_scale, 0.0),
            "sigma_audio": sigma_audio,
            "strength_audio": a_strength,
        })
        frame_cursor += L

    return q_token_idx


def get_raw_tokenizer(clip):
    """Extract the raw SPiece/HF tokenizer from a ComfyUI CLIP object."""
    tokenizer_wrapper = clip.tokenizer
    for attr_name in dir(tokenizer_wrapper):
        if attr_name.startswith("_"):
            continue
        inner = getattr(tokenizer_wrapper, attr_name, None)
        if inner is not None and hasattr(inner, "tokenizer"):
            return inner.tokenizer

    raise RuntimeError(
        f"Could not find raw tokenizer on CLIP object. "
        f"Known attributes: {[a for a in dir(tokenizer_wrapper) if not a.startswith('_')]}"
    )


def map_token_indices(raw_tokenizer, global_prompt, local_prompts):
    """Tokenize global + space-prefixed locals; return (full_prompt, per-local token ranges).

    Uses incremental tokenization to avoid SentencePiece context-dependency issues.
    """
    prefixed_locals = [" " + lp for lp in local_prompts]
    full_prompt = global_prompt + "".join(prefixed_locals)
    has_eos = getattr(raw_tokenizer, "add_eos", False)
    eos_adj = 1 if has_eos else 0

    prev_len = len(raw_tokenizer(global_prompt)["input_ids"]) - eos_adj
    token_ranges = []
    built = global_prompt

    for plp in prefixed_locals:
        built += plp
        cur_len = len(raw_tokenizer(built)["input_ids"]) - eos_adj
        if cur_len <= prev_len:
            raise ValueError(f"Local prompt produced no tokens: '{plp.strip()}'")
        token_ranges.append((prev_len, cur_len))
        prev_len = cur_len

    return full_prompt, token_ranges


def distribute_segment_lengths(num_segments, latent_frames, specified_lengths=None):
    """Validate or auto-distribute segment frame counts, capped to fit within latent_frames."""
    if specified_lengths:
        if len(specified_lengths) != num_segments:
            raise ValueError(
                f"Number of segment_lengths ({len(specified_lengths)}) "
                f"must match number of local prompts ({num_segments})"
            )
        lengths = specified_lengths
    else:
        # ceil division — matches reference implementation
        step = -(-latent_frames // num_segments)
        lengths = [step] * num_segments

    effective = []
    cursor = 0
    for L in lengths:
        end = min(cursor + L, latent_frames)
        effective.append(max(end - cursor, 0))
        cursor = end
    return effective
