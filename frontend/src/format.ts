export function providerLabel(planner: string): string {
  return planner === "azure_openai" ? "Azure OpenAI (fixture-tested)" : "Fixture planner (offline)";
}

export function shortId(value: string, length = 8): string {
  return value.slice(0, length);
}

export function formatJson(value: unknown): string {
  return JSON.stringify(value, null, 2);
}

export function scopeLabel(scope: string): string {
  return scope.replace(":", " / ");
}
