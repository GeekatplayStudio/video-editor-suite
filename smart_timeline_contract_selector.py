import json
import logging


log = logging.getLogger(__name__)


class GAPSmartTimelineContractSelector:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "contracts_json": ("STRING", {"multiline": True, "default": "[]"}),
                "selection_mode": (["array index", "assembly slot"], {"default": "array index"}),
                "selected_index": ("INT", {"default": 1, "min": 1, "max": 9999, "step": 1}),
                "assembly_slot": ("INT", {"default": 0, "min": 0, "max": 9999, "step": 1}),
            },
            "optional": {
                "contracts_json_input": ("STRING", {"forceInput": True}),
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
        "STRING",
        "INT",
        "INT",
        "INT",
        "INT",
        "FLOAT",
        "INT",
        "INT",
        "INT",
        "STRING",
    )
    RETURN_NAMES = (
        "contract_json",
        "timeline_data",
        "local_prompts",
        "segment_lengths",
        "guide_strength",
        "workflow_handoff",
        "recommended_workflows",
        "segment_id",
        "mode",
        "entrypoint",
        "matched_index",
        "assembly_slot",
        "duration_frames",
        "width",
        "duration_seconds",
        "height",
        "seed",
        "found",
        "summary",
    )
    FUNCTION = "select_contract"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    @staticmethod
    def _active_contracts_text(contracts_json, contracts_json_input=None):
        if isinstance(contracts_json_input, str) and contracts_json_input.strip():
            return contracts_json_input
        return contracts_json

    @staticmethod
    def _parse_contracts(active_contracts):
        try:
            parsed = json.loads(active_contracts)
        except Exception as exc:
            raise ValueError(f"Smart Timeline Contract Selector: invalid JSON - {exc}") from exc

        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            if "segment_id" in parsed or "assembly_slot" in parsed or "mode" in parsed:
                return [parsed]
            raise ValueError(
                "Smart Timeline Contract Selector expects a router output array or a single shot contract object."
            )
        raise ValueError("Smart Timeline Contract Selector expects a JSON array or object.")

    @staticmethod
    def _dump_json(value):
        return json.dumps(value, indent=2)

    @staticmethod
    def _contracts_preview(contracts, limit=3):
        preview_items = []
        for index, contract in enumerate(contracts[:limit], start=1):
            preview_items.append(
                f"{index}:{str(contract.get('mode', '')) or '?'}:{str(contract.get('segment_id', '')) or '?'}"
            )
        if len(contracts) > limit:
            preview_items.append(f"...(+{len(contracts) - limit} more)")
        return ", ".join(preview_items) if preview_items else "(empty)"

    @staticmethod
    def _empty_result(summary):
        return (
            "{}",
            "{}",
            "",
            "",
            "",
            "{}",
            "",
            "",
            "",
            "",
            0,
            0,
            0,
            0,
            0.0,
            0,
            0,
            0,
            summary,
        )

    @staticmethod
    def _recommended_workflows_text(contract):
        workflows = contract.get("recommended_workflows", [])
        if isinstance(workflows, list):
            return "\n".join(str(item) for item in workflows)
        if isinstance(workflows, str):
            return workflows
        return ""

    @classmethod
    def _match_contract(cls, contracts, selection_mode, selected_index, assembly_slot):
        if selection_mode == "assembly slot":
            for index, contract in enumerate(contracts, start=1):
                if int(contract.get("assembly_slot", 0) or 0) == int(assembly_slot):
                    return index, contract
            return 0, None

        target_index = int(selected_index)
        if 1 <= target_index <= len(contracts):
            return target_index, contracts[target_index - 1]
        return 0, None

    def select_contract(self, contracts_json, selection_mode, selected_index, assembly_slot, contracts_json_input=None):
        active_contracts = self._active_contracts_text(contracts_json, contracts_json_input)
        contracts = self._parse_contracts(active_contracts)
        matched_index, contract = self._match_contract(contracts, selection_mode, selected_index, assembly_slot)
        contracts_preview = self._contracts_preview(contracts)

        if not contract:
            if selection_mode == "assembly slot":
                summary = (
                    f"Smart Timeline Contract Selector | selection_mode=assembly slot | requested_slot={assembly_slot} "
                    f"| contracts={len(contracts)} | preview={contracts_preview} | no contract found"
                )
            else:
                summary = (
                    f"Smart Timeline Contract Selector | selection_mode=array index | requested_index={selected_index} "
                    f"| contracts={len(contracts)} | preview={contracts_preview} | no contract found"
                )
            log.warning("[SmartTimeline] %s", summary)
            return self._empty_result(summary)

        segment_id = str(contract.get("segment_id", ""))
        mode = str(contract.get("mode", ""))
        entrypoint = str(contract.get("entrypoint", ""))
        local_prompts = str(contract.get("local_prompts", contract.get("prompt", "")) or "")
        segment_lengths = str(contract.get("segment_lengths", "") or "")
        guide_strength = str(contract.get("guide_strength", "") or "")
        workflow_handoff = contract.get("workflow_handoff", {})
        timeline_data = contract.get("timeline_data", {})
        duration_frames = int(contract.get("duration_frames", 0) or 0)
        duration_seconds = float(contract.get("duration_seconds", 0.0) or 0.0)
        width = int(contract.get("width", 0) or 0)
        height = int(contract.get("height", 0) or 0)
        seed = int(contract.get("seed", 0) or 0)
        matched_slot = int(contract.get("assembly_slot", 0) or 0)
        recommended_workflows = self._recommended_workflows_text(contract)

        summary = (
            f"Smart Timeline Contract Selector | selection_mode={selection_mode} | requested_index={selected_index} "
            f"| requested_slot={assembly_slot} | matched_index={matched_index} | contracts={len(contracts)} "
            f"| slot={matched_slot} | segment_id={segment_id or '(none)'} | mode={mode or '(unknown)'} "
            f"| entrypoint={entrypoint or '(unknown)'} | duration_frames={duration_frames} "
            f"| duration_seconds={duration_seconds:.2f} | size={width}x{height} | seed={seed}"
        )
        log.info("[SmartTimeline] %s", summary)

        return (
            self._dump_json(contract),
            self._dump_json(timeline_data),
            local_prompts,
            segment_lengths,
            guide_strength,
            self._dump_json(workflow_handoff),
            recommended_workflows,
            segment_id,
            mode,
            entrypoint,
            matched_index,
            matched_slot,
            duration_frames,
            width,
            duration_seconds,
            height,
            seed,
            1,
            summary,
        )