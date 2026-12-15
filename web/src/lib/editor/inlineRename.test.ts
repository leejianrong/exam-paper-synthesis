import { describe, expect, it, vi } from 'vitest'
import { InlineRename } from './inlineRename.svelte'

function setup(current = 'Ratio review', saved = true) {
  const onSave = vi.fn(async () => saved)
  const focusBack = vi.fn()
  const r = new InlineRename({ current: () => current, onSave, focusBack })
  const input = document.createElement('input')
  document.body.append(input)
  r.input = input
  return { r, onSave, focusBack, input }
}

const submit = () => new SubmitEvent('submit', { cancelable: true })

describe('InlineRename', () => {
  it('start fills the field with the current name, opens it and focuses and selects the input', async () => {
    const { r, input } = setup()
    const select = vi.spyOn(input, 'select')
    await r.start()
    expect(r.renaming).toBe(true)
    expect(r.name).toBe('Ratio review')
    expect(document.activeElement).toBe(input)
    expect(select).toHaveBeenCalled()
  })

  it('saves the trimmed name, then closes and gives focus back', async () => {
    const { r, onSave, focusBack } = setup()
    await r.start()
    r.name = '  Ratio review (Term 3)  '
    const e = submit()
    await r.save(e)
    expect(e.defaultPrevented).toBe(true)
    expect(onSave).toHaveBeenCalledWith('Ratio review (Term 3)')
    expect(r.renaming).toBe(false)
    expect(r.busy).toBe(false)
    expect(focusBack).toHaveBeenCalledOnce()
  })

  it('refuses an empty name: no request, the field stays open', async () => {
    const { r, onSave, focusBack } = setup()
    await r.start()
    r.name = '   '
    await r.save(submit())
    expect(onSave).not.toHaveBeenCalled()
    expect(r.renaming).toBe(true)
    expect(focusBack).not.toHaveBeenCalled()
  })

  it('an unchanged name (after trimming) closes without a request', async () => {
    const { r, onSave, focusBack } = setup()
    await r.start()
    r.name = ' Ratio review '
    await r.save(submit())
    expect(onSave).not.toHaveBeenCalled()
    expect(r.renaming).toBe(false)
    expect(focusBack).toHaveBeenCalledOnce()
  })

  it('a failed save keeps the field open with the typed name', async () => {
    const { r, onSave, focusBack } = setup('Ratio review', false)
    await r.start()
    r.name = 'Prelims'
    await r.save(submit())
    expect(onSave).toHaveBeenCalledWith('Prelims')
    expect(r.renaming).toBe(true)
    expect(r.name).toBe('Prelims')
    expect(r.busy).toBe(false)
    expect(focusBack).not.toHaveBeenCalled()
  })

  it('is busy while saving and ignores a second submit', async () => {
    let finish: (ok: boolean) => void = () => {}
    const onSave = vi.fn(() => new Promise<boolean>((res) => (finish = res)))
    const r = new InlineRename({ current: () => 'A', onSave, focusBack: () => {} })
    await r.start()
    r.name = 'B'
    const first = r.save(submit())
    expect(r.busy).toBe(true)
    await r.save(submit())
    expect(onSave).toHaveBeenCalledOnce()
    finish(true)
    await first
    expect(r.busy).toBe(false)
    expect(r.renaming).toBe(false)
  })

  it('Escape backs out and gives focus back; other keys do nothing', async () => {
    const { r, onSave, focusBack } = setup()
    await r.start()
    const other = new KeyboardEvent('keydown', { key: 'a', cancelable: true })
    r.onKey(other)
    expect(other.defaultPrevented).toBe(false)
    expect(r.renaming).toBe(true)
    const esc = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true })
    r.onKey(esc)
    expect(esc.defaultPrevented).toBe(true)
    expect(r.renaming).toBe(false)
    await vi.waitFor(() => expect(focusBack).toHaveBeenCalledOnce())
    expect(onSave).not.toHaveBeenCalled()
  })
})
