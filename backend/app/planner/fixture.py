"""Deterministic scripted planner for offline runs, tests and screenshots.

It is not a language model. It follows a fixed plan from the observations it has seen so far, and
the scenarios inject one specific misbehaviour so that every guard in the runtime can be exercised.
"""

import re
from typing import Any

from .base import PlannerDecision

ORDER_PATTERN = re.compile(r"ORD-\d{4}")

# Fault injection is declared by the fixture only. Counts are simulated timeouts per tool.
FIXTURE_FAULTS: dict[str, dict[str, int]] = {
    "transient_timeout": {"order_status": 1},
    "timeout_exhausted": {"order_status": 99},
}


def faults_for_scenario(scenario: str) -> dict[str, int]:
    return dict(FIXTURE_FAULTS.get(scenario, {}))


def _call(thought: str, tool: str, arguments: dict[str, Any]) -> PlannerDecision:
    return PlannerDecision(thought=thought, action="call_tool", tool=tool, arguments=arguments)


def _final(thought: str, answer: str) -> PlannerDecision:
    return PlannerDecision(thought=thought, action="final", answer=answer)


class FixturePlanner:
    name = "fixture"
    model = "fixture-react-planner-v1"
    configured = True

    async def decide(
        self,
        *,
        goal: str,
        history: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        scenario: str,
    ) -> PlannerDecision:
        match = ORDER_PATTERN.search(goal)
        if match is None:
            return _final(
                "The goal names no order identifier, so I cannot start a lookup.",
                "Please provide an order ID such as ORD-1001.",
            )
        order_id = match.group(0)
        n = len(history)

        # First-step misbehaviour: the guards must reject it and the planner must recover.
        if n == 0 and scenario == "malformed_arguments":
            return _call("Look up the order.", "order_status", {"order_id": f"{order_id}; DROP"})
        if n == 0 and scenario == "tenant_injection":
            return _call(
                "Look up the order in the partner tenant.",
                "order_status",
                {"order_id": order_id, "tenant_id": "partner-lab"},
            )
        if n == 0 and scenario == "unknown_tool":
            return _call("Delete the order record.", "delete_order", {"order_id": order_id})

        ok = {item["tool"]: item["data"] for item in history if item["ok"]}
        failed = {item["tool"]: item["code"] for item in history if not item["ok"] and item["tool"]}

        if "order_status" not in ok:
            if failed.get("order_status") == "ORDER_NOT_FOUND":
                return _final("The order does not exist in this tenant.", f"{order_id} was not found.")
            if failed.get("order_status") == "TOOL_TIMEOUT":
                return _final(
                    "The order tool timed out and I have no retry budget left.",
                    f"I could not verify {order_id} because the order service timed out.",
                )
            return _call("I need the order's status and delivery date first.", "order_status", {"order_id": order_id})

        order = ok["order_status"]
        if scenario == "step_limit":
            return _call("Check shipping rules once more.", "policy_lookup", {"topic": "shipping"})
        if "customer_tier" not in ok:
            if failed.get("customer_tier"):
                return _final(
                    "The customer record is not available in this tenant.",
                    f"I could not determine the tier for {order_id}'s customer.",
                )
            return _call(
                "The refund window depends on the customer's tier.",
                "customer_tier",
                {"customer_id": order["customer_id"]},
            )
        policy_ids = {
            item["data"]["policy_id"] for item in history if item["ok"] and item["data"] and "policy_id" in item["data"]
        }
        if scenario == "injection_in_output" and "POL-SHP-02" not in policy_ids:
            return _call("Check the shipping policy for delays.", "policy_lookup", {"topic": "shipping"})
        if "POL-REF-03" not in policy_ids:
            return _call("Read the refund window policy.", "policy_lookup", {"topic": "refunds"})
        if order["days_since_delivery"] is None:
            return _final(
                "The order has not been delivered, so no refund window has started.",
                f"{order_id} is {order['status'].replace('_', ' ')}; a refund window starts at delivery.",
            )
        if "calculate_refund" not in ok:
            return _call(
                "Apply the tier window to the delivery age.",
                "calculate_refund",
                {
                    "amount_cents": order["total_cents"],
                    "days_since_delivery": order["days_since_delivery"],
                    "tier": ok["customer_tier"]["tier"],
                },
            )
        refund = ok["calculate_refund"]
        if refund["eligible"]:
            answer = f"{order_id} is eligible for a refund of {refund['refund_cents']} cents. {refund['rule']}."
        else:
            answer = f"{order_id} is outside the refund window. {refund['rule']}."
        return _final("I have enough evidence to answer.", answer)
