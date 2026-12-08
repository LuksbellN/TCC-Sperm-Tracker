import { useId, useLayoutEffect, useRef, useState } from 'react'
import type { KeyboardEvent } from 'react'
import { createPortal } from 'react-dom'

type Option<Value extends string> = { value: Value; label: string }

type SelectProps<Value extends string> = {
  label: string
  accessibleLabel?: string
  options: readonly Option<Value>[]
  value: Value
  onChange: (value: Value) => void
}

function searchable(text: string) {
  return text.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR')
}

export default function PortalSelect<Value extends string>({
  label, accessibleLabel = label, options, value, onChange,
}: SelectProps<Value>) {
  const id = useId()
  const trigger = useRef<HTMLButtonElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const typed = useRef({ query: '', time: 0 })
  const [active, setActive] = useState<number | null>(null)
  const selected = options.findIndex(option => option.value === value)
  const open = active !== null
  const listId = `${id}-options`

  function close() {
    typed.current = { query: '', time: 0 }
    setActive(null)
  }

  useLayoutEffect(() => {
    if (!open) return
    const button = trigger.current
    const menu = list.current
    if (!button || !menu) return

    function position(event?: Event) {
      if (!button || !menu || (event?.target instanceof Node && menu.contains(event.target))) return
      const rect = button.getBoundingClientRect()
      const inset = 8
      const gap = 6
      const viewportWidth = document.documentElement.clientWidth || window.innerWidth
      const viewportHeight = document.documentElement.clientHeight || window.innerHeight
      const width = Math.min(Math.max(rect.width, 196), viewportWidth - 2 * inset)
      const below = viewportHeight - rect.bottom - gap - inset
      const above = rect.top - gap - inset
      const desired = Math.min(menu.scrollHeight, 280)
      const opensAbove = below < desired && above > below
      const height = Math.max(0, Math.min(280, opensAbove ? above : below))

      menu.style.width = `${width}px`
      menu.style.left = `${Math.max(inset, Math.min(rect.left, viewportWidth - width - inset))}px`
      menu.style.maxHeight = `${height}px`
      menu.style.top = `${opensAbove ? rect.top - gap - menu.offsetHeight : rect.bottom + gap}px`
    }

    function dismiss(event: PointerEvent) {
      if (event.target instanceof Node && !button?.contains(event.target) && !menu?.contains(event.target)) close()
    }

    position()
    document.addEventListener('pointerdown', dismiss)
    window.addEventListener('resize', position)
    window.addEventListener('scroll', position, true)
    return () => {
      document.removeEventListener('pointerdown', dismiss)
      window.removeEventListener('resize', position)
      window.removeEventListener('scroll', position, true)
    }
  }, [open])

  useLayoutEffect(() => {
    if (active !== null) list.current?.children[active]?.scrollIntoView?.({block:'nearest', inline:'nearest'})
  }, [active])

  function choose(index: number) {
    const option = options[index]
    if (option && option.value !== value) onChange(option.value)
    close()
  }

  function keyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const { key } = event
    const last = options.length - 1
    if (key === 'Tab') {
      if (active !== null) choose(active)
      return
    }
    if (key === 'Escape' && open) {
      event.preventDefault()
      event.stopPropagation()
      close()
      return
    }
    if (['ArrowDown', 'ArrowUp', 'Home', 'End', 'Enter', ' '].includes(key)) {
      event.preventDefault()
      if (key === 'Home') setActive(0)
      else if (key === 'End') setActive(last)
      else if (active === null) setActive(Math.max(0, selected))
      else if (key === 'ArrowDown') setActive(Math.min(last, active + 1))
      else if (key === 'ArrowUp') setActive(Math.max(0, active - 1))
      else choose(active)
      return
    }
    if (key.length !== 1 || event.ctrlKey || event.altKey || event.metaKey || event.nativeEvent.isComposing) return

    const now = Date.now()
    const letter = searchable(key)
    const previous = now - typed.current.time <= 650 ? typed.current.query : ''
    const query = previous === letter ? letter : previous + letter
    typed.current = { query, time: now }
    const start = previous && previous !== letter ? 0 : (active ?? selected) + 1
    for (let offset = 0; offset < options.length; offset++) {
      const index = (start + offset) % options.length
      if (searchable(options[index].label).startsWith(query)) {
        setActive(index)
        break
      }
    }
  }

  return <div className="portal-select">
    <label htmlFor={id}>{label}</label>
    <button ref={trigger} id={id} type="button" role="combobox" className="portal-select-trigger"
      aria-label={accessibleLabel} aria-expanded={open} aria-controls={open ? listId : undefined}
      aria-activedescendant={active === null ? undefined : `${listId}-${active}`}
      disabled={!options.length}
      onClick={() => open ? close() : setActive(Math.max(0, selected))}
      onKeyDown={keyDown}
      onBlur={event => { if (!list.current?.contains(event.relatedTarget)) close() }}>
      <span>{options[selected]?.label ?? 'Selecionar'}</span>
      <svg aria-hidden="true" viewBox="0 0 20 20" fill="none"><path d="m5 7.5 5 5 5-5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/></svg>
    </button>
    {open && createPortal(<div id={listId} ref={list} className="portal-select-menu" role="listbox" aria-label={accessibleLabel}>
      {options.map((option, index) => <div id={`${listId}-${index}`} key={option.value} role="option"
        aria-selected={index === selected} data-active={index === active ? 'true' : undefined}
        className="portal-select-option" onMouseDown={event => event.preventDefault()}
        onClick={() => choose(index)}>
        <span>{option.label}</span>
        {index === selected && <svg aria-hidden="true" viewBox="0 0 20 20" fill="none"><path d="m4.5 10 3.5 3.5 7.5-7.5" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"/></svg>}
      </div>)}
    </div>, document.body)}
  </div>
}
