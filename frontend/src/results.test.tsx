import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { Results } from './results'
import type { Detail } from './results'

const detail: Detail = {id:'example', video_id:'13', status:'evaluated', fps:10, frame_count:10,
  width:100,height:50,timeline:null,tracks:[],video_available:true,downloads:[],tracker:{},
  input_detections:5, observations:3, track_count:2,
  metrics:{scores:{MOTA:.5,IDF1:.4,HOTA:.3,DetA:.2,AssA:.1},
    counts:{TP:2,FN:1,FP:1,IDSW:1,Frag:1},reference_observations:3,reference_identities:1,
    thresholds:{clear_iou_threshold:.5,identity_iou_threshold:.5}}}

describe('plain language comparison', () => {
  it('explains repeated appearances and compares tracked output rather than raw detector count', () => {
    render(<Results detail={detail} filter={vi.fn()}/> )
    expect(screen.getByRole('heading',{name:'VISEM e resultado do rastreamento'})).toBeTruthy()
    expect(screen.getByText(/Mesmo espermatozoide em 10 imagens = 10 registros/)).toBeTruthy()
    expect(screen.getByRole('img',{name:'VISEM: 2 posições coincidiram; 1 ficou sem detecção'})).toBeTruthy()
    expect(screen.getByRole('img',{name:'Rastreamento: 2 posições coincidiram; 1 ficou sem marcação no VISEM'})).toBeTruthy()
    expect(screen.getByText(/A comparação usa a saída do rastreador/)).toBeTruthy()
    expect(screen.getByText('O detector registrou 5 posições. O rastreador publicou 3.')).toBeTruthy()
    const details=screen.getByText('Termos e critérios da comparação').closest('details')!
    expect(details.open).toBe(false)
    fireEvent.click(screen.getByText('Termos e critérios da comparação'))
    expect(screen.getByText(/Falso negativo/)).toBeTruthy()
    expect(screen.getByText(/Falso positivo/)).toBeTruthy()
  })
  it('keeps simple labels connected to the correct scientific event filters', () => {
    const filter=vi.fn()
    render(<Results detail={detail} filter={filter}/> )
    fireEvent.click(screen.getByRole('button',{name:'Ver detecções que faltaram'}))
    expect(filter).toHaveBeenLastCalledWith('FN')
    fireEvent.click(screen.getByRole('button',{name:'Ver detecções sem marcação no VISEM'}))
    expect(filter).toHaveBeenLastCalledWith('FP')
    fireEvent.click(screen.getByRole('button',{name:'Ver trocas de identidade'}))
    expect(filter).toHaveBeenLastCalledWith('IDSW')
    fireEvent.click(screen.getByRole('button',{name:'Ver retomadas após interrupção'}))
    expect(filter).toHaveBeenLastCalledWith('Frag')
  })
})
