import json
import logging


log = logging.getLogger(__name__)


class GAPSmartTimelineDirectorBridge:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "contract_json": ("STRING", {"multiline": True, "default": "{}"}),
                "global_prompt_override": ("STRING", {"multiline": True, "default": ""}),
            },
            "optional": {
                "contract_json_input": ("STRING", {"forceInput": True}),
            },
        }

    RETURN_TYPES = (
        "STRING",
        "STRING",
        "INT",
        "FLOAT",
        "FLOAT",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "INT",
        "INT",
        "STRING",
        "STRING",
        "INT",
        "STRING",
    )
    RETURN_NAMES = (
        "contract_json",
        "global_prompt",
        "duration_frames",
        "duration_seconds",
        "frame_rate",
        "timeline_data",
        "local_prompts",
        "segment_lengths",
        "guide_strength",
        "custom_width",
        "custom_height",
        "segment_id",
        "negative_prompt",
        "director_ready",
        "summary",
    )
    FUNCTION = "build_director_inputs"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    @staticmethod
    def _active_contract_text(contract_json, contract_json_input=None):
        if isinstance(contract_json_input, str) and contract_json_input.strip():
            return contract_json_input
        return contract_json

    @staticmethod
    def _parse_contract(active_contract):
        try:
            parsed = json.loads(active_contract)
        except Exception as exc:
            raise ValueError(f"Smart Timeline Director Bridge: invalid contract JSON - {exc}") from exc

        if isinstance(parsed, list):
            if len(parsed) != 1:
                raise ValueError(
                    "Smart Timeline Director Bridge expects one contract object or a single-item contract array."
                )
            parsed = parsed[0]

        if not isinstance(parsed, dict):
            raise ValueError("Smart Timeline Director Bridge expects a contract object.")
        return parsed

    @staticmethod
    def _dump_json(value):
        return json.dumps(value, indent=2)

    def build_director_inputs(self, contract_json, global_prompt_override, contract_json_input=None):
        active_contract = self._active_contract_text(contract_json, contract_json_input)
        contract = self._parse_contract(active_contract)

        entrypoint = str(contract.get("entrypoint", ""))
        mode = str(contract.get("mode", ""))
        segment_id = str(contract.get("segment_id", ""))
        duration_frames = int(contract.get("duration_frames", 0) or 0)
        duration_seconds = float(contract.get("duration_seconds", 0.0) or 0.0)
        frame_rate = 0.0
        if duration_frames > 0 and duration_seconds > 0:
            frame_rate = float(duration_frames / duration_seconds)

        contract_prompt = str(contract.get("global_prompt", contract.get("prompt", "")) or "").strip()
        timeline_payload = contract.get("timeline_data", {})
        timeline_data = self._dump_json(timeline_payload)
        local_prompts = str(contract.get("local_prompts", contract_prompt) or "")
        segment_lengths = str(contract.get("segment_lengths", "") or "")
        guide_strength = str(contract.get("guide_strength", "") or "")
        custom_width = int(contract.get("width", 0) or 0)
        custom_height = int(contract.get("height", 0) or 0)
        negative_prompt = str(contract.get("negative_prompt", "") or "")
        director_ready = int(entrypoint == "GAPDirector" and bool(timeline_payload))
        timeline_segment_count = len(timeline_payload.get("segments", [])) if isinstance(timeline_payload, dict) else 0
        global_prompt_override_value = str(global_prompt_override or "").strip()
        global_prompt_value = global_prompt_override_value or contract_prompt

        if entrypoint != "GAPDirector":
            readiness_reason = f"entrypoint '{entrypoint or '(empty)'}' is not GAPDirector"
        elif not timeline_segment_count:
            readiness_reason = "timeline_data has no segments"
        else:
            readiness_reason = "ready"

        summary = (
            f"Smart Timeline Director Bridge | segment_id={segment_id or '(none)'} | mode={mode or '(unknown)'} | "
            f"entrypoint={entrypoint or '(unknown)'} | director_ready={director_ready} | "
            f"reason={readiness_reason} | duration_frames={duration_frames} | duration_seconds={duration_seconds:.2f} "
            f"| frame_rate={frame_rate:.2f} | size={custom_width}x{custom_height} | "
            f"timeline_segments={timeline_segment_count} | global_prompt_source="
            f"{'override' if global_prompt_override_value else 'contract' if contract_prompt else 'empty'}"
        )
        (log.info if director_ready else log.warning)("[SmartTimeline] %s", summary)

        return (
            self._dump_json(contract),
            global_prompt_value,
            duration_frames,
            duration_seconds,
            frame_rate,
            timeline_data,
            local_prompts,
            segment_lengths,
            guide_strength,
            custom_width,
            custom_height,
            segment_id,
            negative_prompt,
            director_ready,
            summary,
        )