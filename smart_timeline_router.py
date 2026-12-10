import json


class GAPSmartTimelineRouter:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "timeline_plan": ("STRING", {"multiline": True, "default": "{}"}),
            },
            "optional": {
                "timeline_plan_input": ("STRING", {"forceInput": True}),
            },
        }

    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "STRING", "INT", "INT", "INT", "STRING")
    RETURN_NAMES = (
        "timeline_plan",
        "director_shots",
        "guide_video_shots",
        "first_last_frame_shots",
        "render_queue",
        "director_count",
        "guide_video_count",
        "first_last_frame_count",
        "summary",
    )
    FUNCTION = "route_timeline"
    CATEGORY = "Geekatplay Studio - Vladimir Chopine/Video Editor Suite"

    @staticmethod
    def _active_plan_text(timeline_plan, timeline_plan_input=None):
        if isinstance(timeline_plan_input, str) and timeline_plan_input.strip():
            return timeline_plan_input
        return timeline_plan

    @staticmethod
    def _parse_plan(active_plan):
        try:
            parsed = json.loads(active_plan)
        except Exception as exc:
            raise ValueError(f"Smart Timeline Router: invalid plan JSON - {exc}") from exc

        if isinstance(parsed, list):
            return {"segments": parsed}
        if not isinstance(parsed, dict):
            raise ValueError("Smart Timeline Router expects a planner manifest object or a raw segment array.")
        return parsed

    @staticmethod
    def _dump_json(value):
        return json.dumps(value, indent=2)

    def route_timeline(self, timeline_plan, timeline_plan_input=None):
        active_plan = self._active_plan_text(timeline_plan, timeline_plan_input)
        plan = self._parse_plan(active_plan)
        lane_exports = plan.get("lane_exports")

        if not isinstance(lane_exports, dict):
            raise ValueError(
                "Smart Timeline Router expects `timeline_plan` from GAPSmartTimelinePlanner so `lane_exports` is available."
            )

        director_shots = lane_exports.get("director_shots", [])
        guide_video_shots = lane_exports.get("guide_video_shots", [])
        first_last_frame_shots = lane_exports.get("first_last_frame_shots", [])
        render_queue = plan.get("render_queue", lane_exports.get("render_queue", []))

        summary_lines = [
            "Smart Timeline Router",
            (
                f"director_shots={len(director_shots)} | "
                f"guide_video_shots={len(guide_video_shots)} | "
                f"first_last_frame_shots={len(first_last_frame_shots)} | "
                f"render_queue={len(render_queue)}"
            ),
        ]

        for queue_item in render_queue:
            slot = int(queue_item.get("assembly_slot", 0) or 0)
            segment_id = str(queue_item.get("segment_id", f"segment_{slot:03d}"))
            execution_lane = str(queue_item.get("execution_lane", "unknown"))
            mode = str(queue_item.get("mode", "unknown"))
            contract = queue_item.get("contract")
            workflow_hint = ""
            if isinstance(contract, dict):
                recommended_workflows = contract.get("recommended_workflows")
                if isinstance(recommended_workflows, list) and recommended_workflows:
                    workflow_hint = str(recommended_workflows[0])

            line = f"- slot {slot} | id={segment_id} | lane={execution_lane} | mode={mode}"
            if workflow_hint:
                line += f" | workflow={workflow_hint}"
            summary_lines.append(line)

        return (
            active_plan,
            self._dump_json(director_shots),
            self._dump_json(guide_video_shots),
            self._dump_json(first_last_frame_shots),
            self._dump_json(render_queue),
            int(len(director_shots)),
            int(len(guide_video_shots)),
            int(len(first_last_frame_shots)),
            "\n".join(summary_lines),
        )