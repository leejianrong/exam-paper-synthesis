// Paper layout (P2): the blank working space under a question, the "Ans:" line with its unit,
// and where a question's marks print. The engine (render.py) draws the same thing into the PDF;
// these are the editor-side mirrors of its defaults so the page matches the paper.

import type { SectionPlacement } from "./doc";

export type MarksPlacement = "question" | "answer" | "both";
export const DEFAULT_PLACEMENT: MarksPlacement = "answer";

/** "Marks shown": one vocabulary for the paper setting and each section's (EXA-164). A paper
 * has no `none`; a section can keep its marks to the header sentence. */
export const MARKS_SHOWN: Record<SectionPlacement, string> = {
  none: "In the section header",
  question: "Beside each question",
  answer: "After the Ans: line",
  both: "Both",
};

/** The paper-wide placement: the setting when it is a known one, else `answer` (engine
 * `paper_placement`). */
export function paperPlacement(settings: { marks_placement?: unknown } | undefined): MarksPlacement {
  const chosen = settings?.marks_placement;
  return chosen === "question" || chosen === "answer" || chosen === "both" ? chosen : DEFAULT_PLACEMENT;
}

/** Whether [n] prints beside the question text (engine `_marks_beside` on a paper): for
 * `answer` only when there is no Ans: line to carry it; never in a `none` section. */
export function marksBeside(placement: SectionPlacement, hasLine = true): boolean {
  return placement === "question" || placement === "both" || (placement === "answer" && !hasLine);
}

/** Answers given on the question itself (engine `_NO_LINE`): an option, a drawing or ticks in a
 * table, so no Ans: line and no working space. */
export function onQuestion(answerType: string | undefined): boolean {
  return ["choice", "construction", "tick_table"].includes(answerType ?? "");
}

/** Whether a question asks for ticks in a True / False / Not possible to tell table (EXA-158),
 * which only the engine's print renderer draws. */
export function hasTickTable(q: { question: { parts: Array<{ answer?: { type: string } }> } }): boolean {
  return q.question.parts.some((p) => p.answer?.type === "tick_table");
}

/** A `compound` answer's two units (EXA-198), whose Ans: line has two blanks,
 * "Ans: ____ h ____ min" (engine `answer_pair`); null for every other answer. */
export function answerPair(
  answer: { type: string; parts?: Array<unknown> } | undefined,
): [string, string] | null {
  if (answer?.type !== "compound") return null;
  const units = (answer.parts ?? []).map((p) =>
    p && typeof p === "object" && "unit" in p ? String((p as { unit: unknown }).unit) : "",
  );
  return units.length === 2 && units.every(Boolean) ? [units[0], units[1]] : null;
}

/** Whether [n] prints after the Ans: line (engine `_answer_line`). */
export function marksOnLine(placement: SectionPlacement): boolean {
  return placement === "answer" || placement === "both";
}

export interface PaperSettings {
  marks_placement?: MarksPlacement;
  /** Paper time in minutes (P4); printed in the paper header. */
  time_min?: number | null;
  /** How the answer key prints (P5); both default to shown. */
  key_options?: KeyOptions;
  /** The first question's number (EXA-134); Booklet B carries on from Booklet A at 16. */
  number_from?: number | null;
  /** A topic worksheet (EXA-226, document schema 1.19.0); absent on a paper. */
  worksheet?: { level: string; topic: string };
}

/** The paper's first question number (the engine's `number_from`). */
export function numberFrom(settings: PaperSettings | undefined): number {
  return settings?.number_from || 1;
}

export type KeyLayout = "full" | "compact";

export interface KeyOptions {
  show_question?: boolean;
  show_scheme?: boolean;
  /** compact = the school key (new papers' default, EXA-159): an answer grid for multiple
   *  choice and a table of short working with "Ans:"; full = worked solutions (EXA-142). */
  layout?: KeyLayout;
  /** School key only (EXA-159): print each question's marks. */
  show_marks?: boolean;
  /** School key only (EXA-159): show 1-mark questions' working; off = the answer alone. */
  one_mark_working?: boolean;
}

/** The on/off key options a teacher can flip. */
export type KeyToggle = "show_question" | "show_scheme" | "show_marks" | "one_mark_working";

/** The key options with defaults filled in (the engine's `key_options`). An absent option
 *  keeps the behaviour a paper had before it existed; new papers write theirs explicitly. */
export function keyOptionsOf(settings: PaperSettings | undefined): Required<KeyOptions> {
  const given = settings?.key_options;
  return {
    show_question: given?.show_question ?? true,
    show_scheme: given?.show_scheme ?? true,
    layout: given?.layout ?? "full",
    show_marks: given?.show_marks ?? false,
    one_mark_working: given?.one_mark_working ?? true,
  };
}

/** Pixels per millimetre on screen (CSS: 96 px per inch). */
export const PX_PER_MM = 96 / 25.4;
export const MAX_SPACE_MM = 250;

/** Blank working space for a question worth `marks`: 20 mm plus 15 mm a mark (engine mirror). */
export function defaultSpaceMm(marks: number | null | undefined): number {
  return 20 + 15 * Math.max(marks ?? 2, 1);
}

export const SPACE_PRESETS: Array<{ label: string; mm: number }> = [
  { label: "S", mm: 35 },
  { label: "M", mm: 60 },
  { label: "L", mm: 90 },
  { label: "XL", mm: 130 },
];

/** Round a drag result to 5 mm and keep it on the page. */
export function clampSpaceMm(mm: number): number {
  return Math.min(MAX_SPACE_MM, Math.max(0, Math.round(mm / 5) * 5));
}

/** The units a teacher can print after "Ans:" (the canonical vocabulary, with print labels). */
export const UNIT_CHOICES: Array<{ value: string; label: string }> = [
  { value: "", label: "none" },
  { value: "$", label: "$" },
  { value: "cents", label: "cents" },
  { value: "degrees", label: "°" },
  { value: "%", label: "%" },
  { value: "cm", label: "cm" },
  { value: "m", label: "m" },
  { value: "km", label: "km" },
  { value: "mm", label: "mm" },
  { value: "cm^2", label: "cm²" },
  { value: "m^2", label: "m²" },
  { value: "cm^3", label: "cm³" },
  { value: "m^3", label: "m³" },
  { value: "ml", label: "mℓ" },
  { value: "l", label: "ℓ" },
  { value: "g", label: "g" },
  { value: "kg", label: "kg" },
  { value: "s", label: "s" },
  { value: "min", label: "min" },
  { value: "h", label: "h" },
  { value: "km/h", label: "km/h" },
  { value: "m/s", label: "m/s" },
  { value: "m/min", label: "m/min" },
  { value: "l/min", label: "ℓ/min" },
  { value: "marbles", label: "marbles" },
  { value: "items", label: "items" },
  { value: "people", label: "people" },
  { value: "units", label: "units" },
];

/** What prints before and after the blank for `unit` (engine `unit_parts` mirror). */
export function unitParts(unit: string | null | undefined): {
  before: string;
  after: string;
} {
  if (!unit) return { before: "", after: "" };
  if (unit === "$") return { before: "$", after: "" };
  const hit = UNIT_CHOICES.find((u) => u.value === unit);
  return { before: "", after: hit ? hit.label : unit };
}

/** The per-question print layout a block carries in its attrs. */
export interface BlockLayout {
  space_mm: number | null;
  ans_unit: string | null;
}

export function layoutOf(
  attrs: Record<string, unknown> | undefined,
): BlockLayout {
  const mm = attrs?.space_mm;
  const unit = attrs?.ans_unit;
  return {
    space_mm: typeof mm === "number" ? mm : null,
    ans_unit: typeof unit === "string" ? unit : null,
  };
}
