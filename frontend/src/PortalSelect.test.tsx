import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import PortalSelect from './PortalSelect'

const options = [
  {value:'', label:'Todos os casos'},
  {value:'FN', label:'Faltou uma detecção'},
  {value:'IDSW', label:'Troca de ID'},
] as const

function Fixture() {
  const [value, setValue] = useState('')
  return <><PortalSelect label="Tipo de diferença" options={options} value={value} onChange={setValue}/>
    <button type="button">Outro controle</button></>
}

describe('PortalSelect', () => {
  it('explores options with the keyboard and only changes the value on confirmation', () => {
    render(<Fixture/>)
    const trigger = screen.getByRole('combobox', {name:'Tipo de diferença'})
    trigger.focus()
    fireEvent.keyDown(trigger, {key:'ArrowDown'})
    fireEvent.keyDown(trigger, {key:'End'})
    const option = screen.getByRole('option', {name:'Troca de ID'})
    expect(trigger.getAttribute('aria-activedescendant')).toBe(option.id)
    expect(trigger.textContent).toContain('Todos os casos')
    fireEvent.keyDown(trigger, {key:'Enter'})
    expect(trigger.textContent).toContain('Troca de ID')
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(document.activeElement).toBe(trigger)
  })

  it('cancels a preview with Escape or a pointer press outside', () => {
    render(<Fixture/>)
    const trigger = screen.getByRole('combobox')
    fireEvent.keyDown(trigger, {key:'f'})
    const match = screen.getByRole('option', {name:'Faltou uma detecção'})
    expect(trigger.getAttribute('aria-activedescendant')).toBe(match.id)
    fireEvent.keyDown(trigger, {key:'Escape'})
    expect(trigger.textContent).toContain('Todos os casos')
    fireEvent.click(trigger)
    fireEvent.keyDown(trigger, {key:'End'})
    fireEvent.pointerDown(screen.getByRole('button', {name:'Outro controle'}))
    expect(screen.queryByRole('listbox')).toBeNull()
    expect(trigger.textContent).toContain('Todos os casos')
  })

  it('commits a typed match on Tab without consuming native focus navigation', () => {
    render(<Fixture/>)
    const trigger = screen.getByRole('combobox')
    fireEvent.keyDown(trigger, {key:'f'})
    const match = screen.getByRole('option', {name:'Faltou uma detecção'})
    expect(trigger.getAttribute('aria-activedescendant')).toBe(match.id)
    expect(fireEvent.keyDown(trigger, {key:'Tab'})).toBe(true)
    expect(trigger.textContent).toContain('Faltou uma detecção')
    expect(screen.queryByRole('listbox')).toBeNull()
  })
})
