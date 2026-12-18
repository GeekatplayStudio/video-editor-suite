import json


class GAPSmartTimelineHandoffBridge:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "contract_json": ("STRING", {"multiline": True, "default": "{}"}),
                "prompt_override": ("STRING", {"multiline": True, "default": ""}),
                "negative_prompt_override": ("STRING", {"multiline": True, "default": ""}),
            },
            "optional": {
                "contract_json_input": ("STRING", {"forceInput": True}),
            },
        }

    RETURN_TYPES = (
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "STRING",
        "INT",
        "FLOAT",
        "FLOAT",
        "INT",
        "INT",
        "INT",
        "STRING",
        "STRING",
        "STRING",
        "INT",
        "STRING",
        "STRING",
        "FLOAT",
        "FLOAT",
        "INT",
        "INT",
    )
    RETURN_NAMES = (
        "contract_json",
        "workflow_handoff",
        "prompt",
        "negative_prompt",
        "guide_video_path",
        "first_frame_path",
        "last_frame_path",
        "use_case",
        "recommended_workflows",
        "target_duration_frames",
        "target_duration_seconds",
        "frame_rate",
        "custom_width",
        "custom_height",
        "seed",
        "segment_id",
        "mode",
        "entrypoint",
        "handoff_ready",
        "summary",
        "speech_audio_path",
        "speech_trim_start_seconds",
        "speech_gain",
        "lipsync_audio_ready",
        "target_duration_seconds_int",
    )
    FUNCTION = "build_handoff_inputs"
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
            raise ValueError(f"Smart Timeline Handoff Bridge: invalid contract JSON - {exc}") from exc

        if isinstance(parsed, list):
            if len(parsed) != 1:
                raise ValueError(
                    "Smart Timeline Handoff Bridge expects one contract object or a single-item contract array."
                )
            parsed = parsed[0]

        if not isinstance(parsed, dict):
            raise ValueError("Smart Timeline Handoff Bridge expects a contract object.")
        return parsed

    @staticmethod
    def _dump_json(value):
        return json.dumps(value, indent=2)

    @staticmethod
    def _recommended_workflows_text(contract):
        workflows = contract.get("recommended_workflows", [])
        if isinstance(workflows, list):
            return "\n".join(str(item) for item in workflows)
        if isinstance(workflows, str):
            return workflows
        return ""

    def build_handoff_inputs(self, contract_json, prompt_override, negative_prompt_override, contract_json_input=None):
        active_contract = self._active_contract_text(contract_json, contract_json_input)
        contract = self._parse_contract(active_contract)

        workflow_handoff = contract.get("workflow_handoff", {})
        if not isinstance(workflow_handoff, dict):
            workflow_handoff = {}

        prompt = str(prompt_override or "").strip() or str(contract.get("prompt", "") or "")
        negative_prompt = str(negative_prompt_override or "").strip() or str(contract.get("negative_prompt", "") or "")
        guide_video_path = str(workflow_handoff.get("load_video_path", contract.get("guide_video", "")) or "")
        first_frame_path = str(workflow_handoff.get("first_frame_path", contract.get("first_frame", "")) or "")
        last_frame_path = str(workflow_handoff.get("last_frame_path", contract.get("last_frame", "")) or "")
        use_case = str(workflow_handoff.get("use_case", "") or "")
        recommended_workflows = self._recommended_workflows_text(contract)
        target_duration_frames = int(workflow_handoff.get("target_duration_frames", contract.get("duration_frames", 0)) or 0)
        target_duration_seconds = float(contract.get("duration_seconds", 0.0) or 0.0)
        frame_rate = float(target_duration_frames / target_duration_seconds) if target_duration_frames > 0 and target_duration_seconds > 0 else 0.0
        target_duration_seconds_int = max(1, int(round(target_duration_seconds))) if target_duration_seconds > 0 else 0

        target_resolution = workflow_handoff.get("target_resolution", {})
        if not isinstance(target_resolution, dict):
            target_resolution = {}
        custom_width = int(target_resolution.get("width", contract.get("width", 0)) or 0)
        custom_height = int(target_resolution.get("height", contract.get("height", 0)) or 0)

        seed = int(contract.get("seed", 0) or 0)
        segment_id = str(contract.get("segment_id", ""))
        mode = str(contract.get("mode", ""))
        entrypoint = str(contract.get("entrypoint", ""))
        handoff_ready = int(mode in {"v2v", "fflf"} and bool(guide_video_path or first_frame_path or last_frame_path))
        speech_audio_path = str(contract.get("speech_audio", workflow_handoff.get("speech_audio", "")) or "")
        speech_trim_start = int(contract.get("speech_trim_start", workflow_handoff.get("speech_trim_start", 0)) or 0)
        speech_gain = contract.get("speech_gain", workflow_handoff.get("speech_gain"))
        speech_gain = float(1.0 if speech_gain is None else speech_gain)
        lipsync_audio_ready = int(bool(contract.get("lipsync_audio_ready", speech_audio_path)))

        summary = (
            f"Smart Timeline Handoff Bridge | segment_id={segment_id or '(none)'} | mode={mode or '(unknown)'} | "
            f"entrypoint={entrypoint or '(unknown)'} | handoff_ready={handoff_ready}"
        )
        if not handoff_ready:
            summary += " | selected contract is not a guide-video or first/last-frame handoff shot"
        if speech_audio_path:
            summary += " | speech audio available for audio-driven timing or LipSync GAP"

        return (
            self._dump_json(contract),
            self._dump_json(workflow_handoff),
            prompt,
            negative_prompt,
            guide_video_path,
            first_frame_path,
            last_frame_path,
            use_case,
            recommended_workflows,
            target_duration_frames,
            target_duration_seconds,
            frame_rate,
            custom_width,
            custom_height,
            seed,
            segment_id,
            mode,
            entrypoint,
            handoff_ready,
            summary,
            speech_audio_path,
            float(speech_trim_start / frame_rate) if frame_rate > 0 else 0.0,
            speech_gain,
            lipsync_audio_ready,
            target_duration_seconds_int,
        )