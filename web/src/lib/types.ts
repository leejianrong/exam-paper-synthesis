// Pragmatic TypeScript view of the canonical question object — only the fields
// the SPA actually reads. The authoritative contract is the JSON Schema in
// schemas/canonical-question.schema.json; this mirror is deliberately loose
// (optional fields, a broad Answer) so the UI stays resilient to schema growth.

import type { EditOp } from './api'
import type { DiagramSpec } from './diagram'

/** A table cell: a value, empty (null), or a part's answer surface (blank until the key). */
export type TableCell = string | number | null | { answer_for: string }

export interface DataTableSpec {
  caption?: string | null
  headers?: Array<string | number | null> | null
  rows: TableCell[][]
}

export type ValidationStatus = 'pass' | 'fail' | 'unverified'
export type Difficulty = 'easy' | 'medium' | 'hard'

/** A rendered answer. Fields present depend on `type`; kept broad on purpose. */
export interface Answer {
  type: string
  value?: number | string
  /** Required decimal places, when constrained (e.g. money renders at 2 dp). */
  dp?: number | null
  unit?: string
  numerator?: number
  denominator?: number
  /** `ratio` answers: the numbers; `compound` (EXA-198): the larger unit's part, then the smaller's. */
  parts?: Array<number | string | CompoundPart>
  values?: Array<number | string>
  text?: string
  /** `choice` answers: every option is question content; only `correct` is the key. */
  options?: ChoiceOption[]
  correct?: string
  /** `expression` answers: a collected sum of coefficient * symbol^power terms. */
  terms?: ExpressionTerm[]
  /** `tick_table` answers (EXA-158): statements are question content; each `tick` is the key. */
  columns?: string[]
  rows?: TickRow[]
}

/** One unit of a `compound` answer: `{ value: 2, unit: 'h' }` of "2 h 35 min". */
export interface CompoundPart {
  value: number
  unit: string
}

export interface TickRow {
  statement: string
  tick: string
}

export interface ChoiceOption {
  label: string
  text?: string | null
  diagram?: DiagramSpec | null
}

export interface ExpressionTerm {
  coefficient: number
  symbol?: string | null
  power?: number
}

export interface SolutionStep {
  text: string
}

export interface MarkingSchemeRow {
  /** Cambridge-style mark type: M (method), A (accuracy), or B (independent). */
  type: string
  mark: number
  description: string
}

export interface QuestionPart {
  label?: string
  text: string
  marks: number
  answer?: Answer
  solution_steps?: SolutionStep[]
  marking_scheme?: MarkingSchemeRow[]
  diagram?: DiagramSpec | null
}

/** The canonical question object, as consumed by the SPA. */
export interface Question {
  id: string
  seed: number
  blueprint_code: string
  source_type?: string
  parent_id?: string | null
  /** The sampled parameters (generated questions); read by the Edit-names form. */
  parameters?: Record<string, unknown> | null
  question: {
    stem?: string | null
    diagram?: DiagramSpec | null
    /** A data table printed before the parts (EXA-148; schema `question.table`). */
    table?: DataTableSpec | null
    parts: QuestionPart[]
    total_marks: number
  }
  validation: { status: ValidationStatus; checks?: Record<string, unknown> }
  cognitive?: { difficulty?: Difficulty }
  provenance?: { created_by?: string }
  /** A teacher's own question (EXA-90): the editor block it was saved from, inserted as is. */
  freeform?: Record<string, unknown> | null
  /**
   * Engine-computed set of applicable edit ops (KAN-243), attached by the API as
   * a UI hint (not part of the canonical schema). Drives edit-button visibility;
   * the server is still the authoritative guard.
   */
  available_ops?: EditOp[]
}
