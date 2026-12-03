// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test } from "vitest";
import Tools from "./Tools";
import type { ToolDescriptor } from "./types";

afterEach(cleanup);

const tool: ToolDescriptor = {
  name: "order_status", version: "1.0.0", description: "Read one order.", required_scope: "orders:read",
  side_effects: false, idempotent: true, timeout_seconds: 2, allowed_for_caller: false,
  input_schema: { type: "object", required: ["order_id"], properties: { order_id: { type: "string", pattern: "^ORD-\\d{4}$" } } },
  output_schema: { type: "object", properties: { order_id: { type: "string" }, status: { type: "string" } } },
};

test("shows each tool's scope, grant state and input rule from the schema", () => {
  render(<Tools tools={[tool]} />);
  expect(screen.getByText("not granted")).toBeDefined();
  expect(screen.getByText("scope orders / read")).toBeDefined();
  expect(screen.getByRole("table", { name: "order_status input schema" })).toBeDefined();
  expect(screen.getByText("^ORD-\\d{4}$")).toBeDefined();
  expect(screen.getByText("order_id, status")).toBeDefined();
});
