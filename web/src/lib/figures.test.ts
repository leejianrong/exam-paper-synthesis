import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/svelte";
import QuestionCard from "./QuestionCard.svelte";
import QuestionBody from "./editor/QuestionBody.svelte";
import { fmtAnswer } from "./format";
import type { Question } from "./types";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  // The engine draws the server-side figures: echo the view so each option is distinguishable.
  fetchMock.mockImplementation(async (_url: string, init: { body: string }) => {
    const spec = JSON.parse(init.body).diagram;
    return {
      ok: true,
      json: async () => ({ svg: `<svg data-testid="fig-${spec.view}"></svg>` }),
    };
  });
  vi.stubGlobal("fetch", fetchMock);
});

const stack = (view: string) => ({
  type: "cube_stack" as const,
  heights: [
    [2, 1, 0],
    [1, 3, 1],
  ],
  view,
});

const mcq: Question = {
  id: "sourced:x",
  seed: 0,
  blueprint_code: "",
  validation: { status: "pass" },
  question: {
    stem: "The figure shows a stack of cubes.",
    diagram: stack("iso"),
    total_marks: 1,
    parts: [
      {
        text: "Which picture shows the stack from the front?",
        marks: 1,
        diagram: null,
        answer: {
          type: "choice",
          correct: "B",
          options: [
            { label: "A", diagram: stack("side") },
            { label: "B", diagram: stack("front") },
            { label: "C", text: "None of these" },
          ],
        },
      },
    ],
  },
};

describe("stem figures and multiple-choice options", () => {
  for (const [name, Comp] of [
    ["QuestionCard", QuestionCard],
    ["QuestionBody", QuestionBody],
  ] as const) {
    it(`${name} draws the stem, its figure and every option with its figure`, async () => {
      render(Comp as typeof QuestionBody, { props: { q: mcq } });
      expect(
        screen.getByText("The figure shows a stack of cubes."),
      ).toBeInTheDocument();
      await waitFor(() =>
        expect(screen.getByTestId("fig-iso")).toBeInTheDocument(),
      );
      const options = within(screen.getByRole("list", { name: "options" }));
      await waitFor(() =>
        expect(options.getByTestId("fig-front")).toBeInTheDocument(),
      );
      expect(options.getByTestId("fig-side")).toBeInTheDocument();
      expect(options.getByText("None of these")).toBeInTheDocument();
      expect(options.getAllByRole("listitem")).toHaveLength(3);
    });
  }

  it("shows only the correct label as the answer, never a JSON dump", () => {
    render(QuestionCard, { props: { q: mcq } });
    const answer = screen.getByText("Answer").parentElement as HTMLElement;
    expect(answer).toHaveTextContent(/^Answer\s*B$/);
    expect(screen.queryByText(/"type"/)).not.toBeInTheDocument();
  });

  it("a card without a stem or options is unchanged", () => {
    const plain: Question = {
      ...mcq,
      question: {
        total_marks: 1,
        parts: [
          { text: "Plain.", marks: 1, answer: { type: "integer", value: 4 } },
        ],
      },
    };
    render(QuestionBody, { props: { q: plain } });
    expect(
      screen.queryByRole("list", { name: "options" }),
    ).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("options", () => {
  it("tolerates duplicate option labels without throwing", () => {
    const dup: Question = {
      ...mcq,
      question: {
        total_marks: 1,
        parts: [
          {
            text: "q",
            marks: 1,
            answer: {
              type: "choice",
              correct: "A",
              options: [
                { label: "A", text: "x" },
                { label: "A", text: "y" },
              ],
            },
          },
        ],
      },
    };
    render(QuestionBody, { props: { q: dup } });
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
  });
});

describe("fmtAnswer for choice and expression", () => {
  it("names the correct choice (with its text when it has one)", () => {
    expect(fmtAnswer(mcq.question.parts[0].answer)).toBe("B");
    expect(
      fmtAnswer({
        type: "choice",
        correct: "C",
        options: [{ label: "C", text: "None" }],
      }),
    ).toBe("C. None");
  });
  it("prints area and volume units with a superscript, never a caret", () => {
    expect(fmtAnswer({ type: "integer", value: 60, unit: "cm^2" })).toBe("60 cm²");
    expect(fmtAnswer({ type: "quantity", value: 8, unit: "m^3" })).toBe("8 m³");
    expect(fmtAnswer({ type: "integer", value: 51, unit: "degrees" })).toBe("51°");
  });
  it("prints an answer in two units as the key does (EXA-198)", () => {
    expect(
      fmtAnswer({ type: "compound", parts: [{ value: 2, unit: "h" }, { value: 35, unit: "min" }] }),
    ).toBe("2 h 35 min");
    expect(
      fmtAnswer({ type: "compound", parts: [{ value: 3, unit: "l" }, { value: 250, unit: "ml" }] }),
    ).toBe("3 ℓ 250 mℓ");
  });
  it("prints a stated number of decimal places exactly, as the engine does (EXA-198)", () => {
    expect(fmtAnswer({ type: "decimal", value: 12, dp: 1, unit: "km/h" })).toBe("12.0 km/h");
    expect(fmtAnswer({ type: "decimal", value: 3.5, dp: 2, unit: "" })).toBe("3.50");
    expect(fmtAnswer({ type: "decimal", value: 19.8, dp: 2, unit: "$" })).toBe("$19.80");
    // a cm / cm² measure's dp 2 means "at most 2 places" (circles): printed as stored
    expect(fmtAnswer({ type: "decimal", value: 78.5, dp: 2, unit: "cm^2" })).toBe("78.5 cm²");
    expect(fmtAnswer({ type: "integer", value: 30, unit: "%" })).toBe("30%");
  });
  it("prints expression terms plainly", () => {
    expect(
      fmtAnswer({
        type: "expression",
        unit: "m",
        terms: [
          { coefficient: 42, symbol: "π" },
          { coefficient: 84, symbol: null },
        ],
      }),
    ).toBe("(42π + 84) m");
    expect(
      fmtAnswer({
        type: "expression",
        unit: "$",
        terms: [{ coefficient: -17, symbol: "n" }],
      }),
    ).toBe("−$17n");
    expect(
      fmtAnswer({
        type: "expression",
        unit: "%",
        terms: [{ coefficient: 0.30000000000000004, symbol: null }],
      }),
    ).toBe("0.3%");
    expect(
      fmtAnswer({
        type: "expression",
        terms: [
          { coefficient: 1, symbol: "n", power: 2 },
          { coefficient: -3, symbol: "n" },
          { coefficient: -5, symbol: null },
        ],
      }),
    ).toBe("n² − 3n − 5");
  });
});
