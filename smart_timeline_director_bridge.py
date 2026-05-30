import json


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
    CATEGORY = "Geekatplay Studio/Video Editor Suite"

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

        timeline_data = self._dump_json(contract.get("timeline_data", {}))
        local_prompts = str(contract.get("local_prompts", contract.get("prompt", "")) or "")
        segment_lengths = str(contract.get("segment_lengths", "") or "")
        guide_strength = str(contract.get("guide_strength", "") or "")
        custom_width = int(contract.get("width", 0) or 0)
        custom_height = int(contract.get("height", 0) or 0)
        negative_prompt = str(contract.get("negative_prompt", "") or "")
        director_ready = int(entrypoint == "GAPDirector" and bool(contract.get("timeline_data")))

        summary = (
            f"Smart Timeline Director Bridge | segment_id={segment_id or '(none)'} | mode={mode or '(unknown)'} | "
            f"entrypoint={entrypoint or '(unknown)'} | director_ready={director_ready}"
        )
        if not director_ready:
            summary += " | selected contract is not a Director-compatible shot"

        return (
            self._dump_json(contract),
            str(global_prompt_override or ""),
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