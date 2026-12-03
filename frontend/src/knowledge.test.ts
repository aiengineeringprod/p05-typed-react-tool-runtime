import { describe, expect, it } from "vitest";
import { glossary, quizzes, tools } from "./knowledge-data";

describe("Knowledge Base content", () => {
  it("has at least four learning tracks, each with exactly seven well-formed questions", () => {
    const tracks = Object.keys(quizzes);
    expect(tracks.length).toBeGreaterThanOrEqual(4);
    for (const track of tracks) {
      expect(quizzes[track], track).toHaveLength(7);
      for (const question of quizzes[track]) {
        expect(question.options).toHaveLength(3);
        expect([0, 1, 2]).toContain(question.correct);
        expect(question.explanation.length).toBeGreaterThan(20);
        expect(new Set(question.options).size).toBe(3);
      }
    }
  });

  it("uses a distinct prompt for every question", () => {
    const prompts = Object.values(quizzes).flat().map((question) => question.prompt);
    expect(new Set(prompts).size).toBe(prompts.length);
  });

  it("defines a glossary and a framework list that name the project's own concepts", () => {
    expect(glossary.length).toBeGreaterThanOrEqual(12);
    expect(glossary.map(([term]) => term)).toContain("Policy gate");
    expect(tools.map(([name]) => name)).toEqual(expect.arrayContaining(["LangGraph", "Pydantic v2"]));
  });
});
