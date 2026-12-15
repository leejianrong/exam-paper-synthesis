// In-place rename shared by a paper row and a folder heading on "Your papers" (EXA-223).
// start() fills the field with the current name, focuses and selects it; save() trims, ignores
// an empty name or a save already under way, backs out without a request when the name is
// unchanged, and closes only when onSave reports success (the list shows the error otherwise);
// end() closes and gives focus back (to the ⋯ button).
import { tick } from 'svelte'

export class InlineRename {
  renaming = $state(false)
  busy = $state(false)
  name = $state('')
  input: HTMLInputElement | undefined = $state()

  #current: () => string
  #onSave: (name: string) => Promise<boolean>
  #focusBack: () => void

  constructor(opts: {
    /** The name as saved now. */
    current: () => string
    /** Save the trimmed new name; true when it was saved. */
    onSave: (name: string) => Promise<boolean>
    /** Where focus goes when the field closes. */
    focusBack: () => void
  }) {
    this.#current = opts.current
    this.#onSave = opts.onSave
    this.#focusBack = opts.focusBack
  }

  start = async () => {
    this.name = this.#current()
    this.renaming = true
    await tick()
    this.input?.focus()
    this.input?.select()
  }

  end = async () => {
    this.renaming = false
    await tick()
    this.#focusBack()
  }

  save = async (e: SubmitEvent) => {
    e.preventDefault()
    const trimmed = this.name.trim()
    if (!trimmed || this.busy) return
    if (trimmed === this.#current()) return this.end()
    this.busy = true
    const ok = await this.#onSave(trimmed)
    this.busy = false
    if (ok) await this.end()
  }

  /** The field's keydown: Escape backs out. */
  onKey = (e: KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault()
      void this.end()
    }
  }
}
