import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, describe, it, expect, vi } from 'vitest'
import App from './App'

const info = {
  id: 'evaluation', video_id: '13', status: 'evaluated', width: 100, height: 50, fps: 10,
  frame_count: 4, observations: 3, track_count: 1, video_available: true, video_error: null as string | null, scientific_class_id: 0,
  input_detections: 5,
  timeline: [0,1,2,3].map(frame_id => ({frame_id, FP: frame_id === 1 ? 1 : 0, FN: frame_id === 2 ? 1 : 0, IDSW: 0, Frag: 0})),
  metrics: { scores: { MOTA: -.25, IDF1: .5, HOTA: .4, DetA: .5, AssA: .32 },
    reference_observations: 4, reference_identities: 1,
    thresholds: { clear_iou_threshold: .5, identity_iou_threshold: .5 },
    counts: { TP: 2, FP: 1, FN: 2, IDSW: 2, Frag: 0 } },
  tracks: [{ track_id: 7, first_frame: 0, last_frame: 3, observations: 3, missing_frames: 1 }],
  tracker: { iou_threshold: .3, max_age: 3, min_hits: 1 }, downloads: ['tracks.csv', 'metrics.json'],
}

function installFetch(details = info, eventResponse?: (url: string) => {total: number; items: object[]}) {
  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
    const url = String(input)
    if (url === '/api/runs') return new Response(JSON.stringify({ runs: [
      { id: 'evaluation', video_id: '13', status: 'evaluated', video_available: details.video_available, created_at:'2026-10-14T14:00:00Z' },
      { id: 'tracking', video_id: '14', status: 'tracked', video_available: false },
      { id: 'incomplete', video_id: '22', status: 'tracked', video_available: true },
    ], ignored_runs: 0 }))
    if (url === '/api/simulation-inputs') return new Response(JSON.stringify({videos: ['13','14'].map(video_id => ({
      video_id, frame_count: 4, evaluation_available: true, max_age: 3, iou_threshold: .3,
    }))}))
    if (url.endsWith('/image')) return new Response(new Blob(['jpeg']))
    if (url.endsWith('/playback')) return new Response(JSON.stringify({fps:details.fps,
      frame_count: details.frame_count, width: details.width, height: details.height,
      frames: Array.from({length:details.frame_count}, (_,f) => f === 2 ? [] :
        [{track_id:7,box:[15,15,10,10]}])}))
    if (url.includes('/frames/')) {
      const frame = Number(url.split('/frames/')[1].split('?')[0])
      return new Response(JSON.stringify({ frame_id: frame, timestamp_s: frame/10,
        event_counts: {FP: frame === 1 ? 1 : 0, FN: frame === 2 ? 1 : 0, IDSW: 0, Frag: 0},
        observations: frame === 2 ? [] : [{ track_id: 7, box: [15,15,10,10], center: [20,20], segments: [[[20,20]]] }] }))
    }
    if (url.includes('/events')) {
      if (eventResponse) return new Response(JSON.stringify(eventResponse(url)))
      const query = new URL(url, 'http://localhost').searchParams
      const items = query.has('frame_id') && query.get('frame_id') !== '2' ? [] :
        [{ event: 'FN', frame_id: 2, gt_id: 'A', track_id: null, previous_track_id: null,
          iou: null, gt_box: [15,15,10,10], track_box: null }]
      return new Response(JSON.stringify({ total: items.length, items }))
    }
    return new Response(JSON.stringify(url.endsWith('/tracking') ?
      { ...details, id: 'tracking', video_id: '14', metrics: null, timeline: null } : details))
  })
}

function chooseExecution(id: string) {
  const library = within(screen.getByRole('complementary', {name:'Biblioteca de vídeos'}))
  fireEvent.click(library.getByRole('button', {name: id === 'tracking' ? 'Vídeo 14' : 'Vídeo 13'}))
}

function selectedExecution() {
  return screen.getByRole('main').getAttribute('data-selected-run')
}

describe('saved experiment viewer', () => {
  beforeEach(() => window.history.replaceState(null, '', '/?area=laboratorio'))

  it('opens the laboratory from the academic home and returns without losing the selected video', async () => {
    window.history.replaceState(null, '', '/')
    const fetch = installFetch()
    render(<App />)
    expect(screen.getByRole('heading', {level: 1, name:/Rastreamento e avaliação de trajetórias/})).toBeTruthy()
    expect(screen.getByText('Lucas Panonko Assis Belchior')).toBeTruthy()
    expect(screen.getByText(/Bruno Augusto Nassif Travencolo/)).toBeTruthy()
    expect(fetch).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('link', {name:/Abrir laboratório/}))
    await screen.findByRole('heading', {name:'Vídeo 13'})
    chooseExecution('tracking')
    await screen.findByRole('heading', {name:'Vídeo 14'})
    fireEvent.click(screen.getByRole('link', {name:'Sobre o TCC'}))
    expect(screen.getByRole('heading', {level:1, name:/Rastreamento e avaliação de trajetórias/})).toBeTruthy()
    fireEvent.click(screen.getByRole('link', {name:/Abrir laboratório/}))
    expect(await screen.findByRole('heading', {name:'Vídeo 14'})).toBeTruthy()
  })

  it('compares detectors within the same video and tracking protocol', async () => {
    const fetch = installFetch()
    const fallback = fetch.getMockImplementation()!
    const settings = {video_id:'13', status:'evaluated', video_available:true, detector_comparison_group:'same'}
    const faster = {...info, id:'faster', metrics:{...info.metrics, scores:{...info.metrics.scores, HOTA:.55}}}
    fetch.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/api/runs') return new Response(JSON.stringify({runs:[
        {...settings, id:'evaluation', detectors:['yolo']},
        {...settings, id:'faster', detectors:['faster_rcnn']},
        {...settings, id:'watershed', detectors:['watershed'], detector_comparison_group:'other-parameters'},
        {...settings, id:'incomplete', video_id:'22', status:'tracked', detector_comparison_group:undefined},
      ]}))
      if (url === '/api/runs/faster') return new Response(JSON.stringify(faster))
      return fallback(input, init)
    })
    render(<App/>)
    await screen.findByRole('heading', {name:'Vídeo 13'})
    const library = within(screen.getByRole('complementary', {name:'Biblioteca de vídeos'}))
    expect(library.queryByRole('button', {name:'Vídeo 22'})).toBeNull()
    expect(screen.queryByRole('tab', {name:'Modelos'})).toBeNull()
    fireEvent.click(screen.getByRole('tab', {name:'Resultados'}))
    const comparison = within(await screen.findByRole('region', {name:'Comparar detectores'}))
    expect(await comparison.findByText(/teve o maior HOTA, com 15 p.p. acima de YOLO/)).toBeTruthy()
    expect(comparison.getByText('55,00%')).toBeTruthy()
    expect(comparison.queryByRole('rowheader', {name:'Watershed'})).toBeNull()
    fireEvent.click(comparison.getByRole('button', {name:'Analisar execução com Faster R-CNN'}))
    await waitFor(() => expect(selectedExecution()).toBe('faster'))
    expect(screen.getByRole('tab', {name:'Resultados'}).getAttribute('aria-selected')).toBe('true')
    expect(fetch.mock.calls.some(call => String(call[0]).includes('comparacao.json'))).toBe(false)
  })

  it('lists and searches videos without showing executions in the library', async () => {
    installFetch()
    render(<App />)
    const library = within(await screen.findByRole('complementary', {name:'Biblioteca de vídeos'}))
    expect(library.getByRole('button', {name:/Vídeo 13/})).toBeTruthy()
    expect(library.getByRole('button', {name:/Vídeo 14/})).toBeTruthy()
    expect(library.queryByText('Com vídeo')).toBeNull()
    fireEvent.change(library.getByRole('searchbox', {name:'Buscar vídeos'}), {target:{value:'video 14'}})
    expect(library.queryByRole('button', {name:/Vídeo 13/})).toBeNull()
    expect(library.getByRole('button', {name:'Vídeo 14'})).toBeTruthy()
  })
  it('closes the compact-screen library with Escape while searching', async () => {
    installFetch()
    render(<App />)
    await screen.findByRole('heading', {name:'Vídeo 13'})
    fireEvent.click(screen.getByRole('button', {name:'Biblioteca'}))
    const library = within(screen.getByRole('dialog', {name:'Biblioteca de vídeos'}))
    fireEvent.change(library.getByRole('searchbox'), {target:{value:'video 14'}})
    fireEvent.keyDown(library.getByRole('searchbox'), {key:'Escape'})
    expect(screen.queryByRole('dialog', {name:'Biblioteca de vídeos'})).toBeNull()
  })
  it('starts with the video workspace and keeps scientific detail behind deliberate navigation', async () => {
    installFetch()
    render(<App />)
    const evaluation = await screen.findByRole('region', {name:'Avaliação da execução · VISEM'})
    expect(within(evaluation).getByText('-25,00%')).toBeTruthy()
    const video = screen.getByRole('heading', {name:'Vídeo e trajetórias'})
    expect(evaluation.compareDocumentPosition(video) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.getByRole('tab', {name:'Visualização'}).getAttribute('aria-selected')).toBe('true')
    expect(screen.queryByRole('region', {name:'Etapas da execução'})).toBeNull()
    expect(screen.queryByRole('heading', {name:'VISEM e resultado do rastreamento'})).toBeNull()
    expect(screen.queryByRole('math')).toBeNull()
    fireEvent.click(within(evaluation).getByRole('button', {name:'Ver métricas e fórmulas'}))
    expect(screen.getByRole('heading', {name:'VISEM e resultado do rastreamento'})).toBeTruthy()
    for (const formula of screen.getAllByRole('math')) expect(formula.closest('details')?.hasAttribute('open')).toBe(false)
    expect(screen.queryByRole('heading', {name:'Vídeo e trajetórias'})).toBeNull()
    fireEvent.click(screen.getByRole('tab', {name:'Método'}))
    expect(screen.getByRole('region', {name:'Etapas da execução'})).toBeTruthy()
    expect(screen.queryByRole('math')).toBeNull()
  })
  it('rejects an incompatible upload without leaving the selected experiment', async () => {
    const fetch = installFetch()
    render(<App />)
    await screen.findByText('-25,00%')
    fireEvent.click(screen.getByRole('button', {name:'Importar resultado'}))
    fireEvent.change(screen.getByLabelText('Pacote de resultados (.zip)'), {target:{files:[new File(['data'],'dados.csv')]}})
    expect(screen.getByRole('alert').textContent).toContain('arquivo .zip')
    expect((screen.getByRole('button', {name:'Importar e abrir'}) as HTMLButtonElement).disabled).toBe(true)
    expect(fetch.mock.calls.some(call => String(call[0]) === '/api/imports')).toBe(false)
    fireEvent.click(screen.getByRole('button', {name:'Cancelar'}))
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(screen.getByText('-25,00%')).toBeTruthy()
  })
  it('imports a result package and automatically selects its saved execution', async () => {
    const fetch = installFetch()
    const fallback = fetch.getMockImplementation()!
    let imported = false
    fetch.mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/api/imports') {
        imported = true
        return new Response(JSON.stringify({run:{id:'new-run',video_id:'99',status:'evaluated'},video_available:true}))
      }
      if (url === '/api/runs' && imported) return new Response(JSON.stringify({runs:[{id:'new-run',video_id:'99',status:'evaluated',video_available:true}]}))
      if (url === '/api/runs/new-run') return new Response(JSON.stringify({...info,id:'new-run',video_id:'99'}))
      return fallback(input, init)
    })
    render(<App />)
    await screen.findByText('-25,00%')
    fireEvent.click(screen.getByRole('button', {name:'Importar resultado'}))
    const file = new File(['PK-package'], 'resultado.zip', {type:'application/zip'})
    fireEvent.change(screen.getByLabelText('Pacote de resultados (.zip)'), {target:{files:[file]}})
    fireEvent.click(screen.getByRole('button', {name:'Importar e abrir'}))
    await screen.findByRole('heading', {name:'Vídeo 99'})
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(selectedExecution()).toBe('new-run')
    expect(fetch.mock.calls.find(call => String(call[0]) === '/api/imports')?.[1]?.body).toBe(file)
    expect((await screen.findByRole('tab', {name:'Visualização'})).getAttribute('aria-selected')).toBe('true')
  })
  it('keeps the existing result usable after a failed import and allows a retry', async () => {
    const fetch = installFetch()
    const fallback = fetch.getMockImplementation()!
    let resolveImport!: (value: Response) => void
    fetch.mockImplementation((input, init) => String(input) === '/api/imports'
      ? new Promise<Response>(resolve => {resolveImport = resolve}) : fallback(input, init))
    render(<App />)
    await screen.findByText('-25,00%')
    fireEvent.click(screen.getByRole('button', {name:'Importar resultado'}))
    fireEvent.change(screen.getByLabelText('Pacote de resultados (.zip)'), {target:{files:[new File(['PK'], 'resultado.zip')]}})
    fireEvent.click(screen.getByRole('button', {name:'Importar e abrir'}))
    expect((screen.getByRole('button', {name:'Conferindo…'}) as HTMLButtonElement).disabled).toBe(true)
    expect((screen.getByRole('button', {name:'Cancelar'}) as HTMLButtonElement).disabled).toBe(true)
    await act(async () => resolveImport(new Response(JSON.stringify({detail:'O pacote não contém o rastreamento de origem.'}), {status:422})))
    expect(screen.getByRole('alert').textContent).toContain('rastreamento de origem')
    expect((screen.getByRole('button', {name:'Importar e abrir'}) as HTMLButtonElement).disabled).toBe(false)
    fireEvent.click(screen.getByRole('button', {name:'Cancelar'}))
    expect(screen.getByText('-25,00%')).toBeTruthy()
    expect(selectedExecution()).toBe('evaluation')
  })
  it('supports keyboard navigation across the main workspace areas', async () => {
    installFetch()
    render(<App />)
    const viewer = await screen.findByRole('tab', {name:'Visualização'})
    viewer.focus()
    fireEvent.keyDown(viewer, {key:'End'})
    expect(screen.getByRole('tab', {name:'Método'}).getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(screen.getByRole('tab', {name:'Método'}))
    fireEvent.keyDown(document.activeElement!, {key:'Home'})
    expect(screen.getByRole('tab', {name:'Visualização'}).getAttribute('aria-selected')).toBe('true')
  })
  it('explains the three metrics with percentage formulas and their own matching criteria', async () => {
    installFetch()
    render(<App />)
    await screen.findByText('-25,00%')
    fireEvent.click(screen.getByRole('tab', {name:'Resultados'}))
    const summary = within(screen.getByRole('region', {name:'Resumo da execução'}))
    const mota = within(summary.getByRole('group', {name:'MOTA'}))
    const identity = within(summary.getByRole('group', {name:'IDF1'}))
    const hota = within(summary.getByRole('group', {name:'HOTA'}))
    expect(mota.getByText('-25,00%')).toBeTruthy()
    expect(mota.getByText(/5 erros somados e 4 marcações VISEM/)).toBeTruthy()
    expect(mota.getByRole('math', {name:'MOTA = (1 − (FN + FP + IDSW) / GT) × 100%'})).toBeTruthy()
    expect(identity.getByRole('math', {name:'IDF1 = (2 × IDTP) / (2 × IDTP + IDFP + IDFN) × 100%'})).toBeTruthy()
    expect(hota.getByRole('math', {name:'HOTA = média, entre os limiares α, de √(DetAα × AssAα) × 100%'})).toBeTruthy()
    expect(mota.getByText(/detecções sem correspondência e trocas de ID/)).toBeTruthy()
    expect(identity.getByText(/mesmo indivíduo permanecem ligadas ao mesmo ID/)).toBeTruthy()
    expect(identity.getByText(/associação global entre trajetórias/)).toBeTruthy()
    expect(hota.getByText(/raiz em cada um dos 19 limiares/)).toBeTruthy()
    expect(summary.getByText('Registros com ID')).toBeTruthy()
    expect(summary.getByText('Trajetórias criadas')).toBeTruthy()
  })
  it('keeps metric explanations available without inventing values for a pending evaluation', async () => {
    installFetch()
    render(<App />)
    await screen.findByText('-25,00%')
    chooseExecution('tracking')
    await screen.findByRole('heading', {name:'Vídeo 14'})
    fireEvent.click(await screen.findByRole('tab', {name:'Resultados'}))
    const summary = within(screen.getByRole('region', {name:'Resumo da execução'}))
    expect(summary.queryByText('-25,00%')).toBeNull()
    expect(summary.getAllByText('—')).toHaveLength(3)
    expect(summary.getAllByRole('math')).toHaveLength(3)
    expect(within(screen.getByRole('main')).getByText(/Sem avaliação/)).toBeTruthy()
  })
  it('explains the processing stages and uses saved thresholds in the method diagrams', async () => {
    installFetch()
    render(<App />)
    await screen.findByText('-25,00%')
    fireEvent.click(screen.getByRole('tab', {name:'Método'}))
    fireEvent.click(screen.getByText('Diagramas do método e responsabilidades'))
    const general = screen.getByRole('figure', {name:'Fluxo geral da implementação'})
    const cycle = screen.getByRole('figure', {name:'Ciclo de geração das trajetórias'})
    expect(within(general).getByText('Detecção')).toBeTruthy()
    expect(within(general).getByText('Rastreamento')).toBeTruthy()
    expect(within(general).getByText(/VISEM fornece as marcações somente à avaliação/)).toBeTruthy()
    expect(within(cycle).getByText(/Pares com IoU ≥ 0,3 são aceitos/)).toBeTruthy()
    expect(within(cycle).getByText(/Tolerância desta execução: 3 imagens sem detecção/)).toBeTruthy()
    expect(within(cycle).getByText(/Somente posições observadas entram em tracks.csv/)).toBeTruthy()
    expect(within(general).getByText(/CLEAR e Identity: IoU ≥ 0,5/)).toBeTruthy()
  })
  it('plays saved overlays from media timestamps, pauses, seeks and switches runs safely', async () => {
    const fetch = installFetch()
    let callback: VideoFrameRequestCallback | undefined
    vi.spyOn(HTMLMediaElement.prototype, 'play').mockResolvedValue()
    const pause = vi.spyOn(HTMLMediaElement.prototype, 'pause').mockImplementation(() => {})
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      drawImage:vi.fn(), clearRect:vi.fn(), beginPath:vi.fn(), moveTo:vi.fn(), lineTo:vi.fn(),
      stroke:vi.fn(), strokeRect:vi.fn(), fillText:vi.fn(), save:vi.fn(), restore:vi.fn(),
    } as unknown as CanvasRenderingContext2D)
    Object.defineProperty(HTMLVideoElement.prototype, 'requestVideoFrameCallback', {configurable:true,
      value:vi.fn((cb:VideoFrameRequestCallback) => {callback=cb; return 1})})
    Object.defineProperty(HTMLVideoElement.prototype, 'cancelVideoFrameCallback', {configurable:true,value:vi.fn()})
    render(<App />)
    await screen.findByLabelText('Imagem 0 do vídeo original', {}, {timeout:5000})
    const video = await screen.findByLabelText('Reprodutor do vídeo original') as HTMLVideoElement
    Object.defineProperty(video, 'videoWidth', {value:100})
    Object.defineProperty(video, 'videoHeight', {value:50})
    fireEvent.loadedMetadata(video)
    fireEvent.click(screen.getByRole('combobox', {name:'Velocidade de reprodução'}))
    fireEvent.click(screen.getByRole('option', {name:'0,5×'}))
    expect(video.playbackRate).toBe(.5)
    fireEvent.click(await screen.findByRole('button', {name:'Reproduzir vídeo'}))
    await screen.findByRole('button', {name:'Pausar vídeo'})
    await waitFor(() => expect(callback).toBeTypeOf('function'))
    act(() => callback!(0, {mediaTime:.1} as VideoFrameCallbackMetadata))
    expect(screen.getByLabelText('Reprodução do vídeo com trajetórias').className).toContain('visible')
    expect((screen.getByLabelText('Número da imagem') as HTMLInputElement).value).toBe('1')
    expect(fetch.mock.calls.some(c => String(c[0]).endsWith('/frames/1/image'))).toBe(false)
    fireEvent.click(screen.getByRole('button', {name:'Pausar vídeo'}))
    await screen.findByLabelText('Imagem 1 do vídeo original')
    expect(pause).toHaveBeenCalled()
    fireEvent.click(screen.getByRole('combobox', {name:'Histórico da trilha'}))
    fireEvent.click(screen.getByRole('option', {name:'Desde o início até aqui'}))
    await waitFor(() => expect(fetch.mock.calls.some(c => String(c[0]).includes('/frames/1?trail_length=all'))).toBe(true))
    fireEvent.click(screen.getByRole('button', {name:'Reproduzir vídeo'}))
    await screen.findByRole('button', {name:'Pausar vídeo'})
    expect(screen.getByLabelText('Reprodução do vídeo com trajetórias').className).not.toContain('visible')
    fireEvent.click(screen.getByRole('button', {name:'Próxima imagem'}))
    await screen.findByRole('button', {name:'Reproduzir vídeo'})
    await screen.findByLabelText('Imagem 2 do vídeo original')
    act(() => callback!(0, {mediaTime:.3} as VideoFrameCallbackMetadata))
    fireEvent.ended(video)
    expect((screen.getByLabelText('Número da imagem') as HTMLInputElement).value).toBe('2')
    fireEvent.click(screen.getByRole('button', {name:'Reproduzir vídeo'}))
    await screen.findByRole('button', {name:'Pausar vídeo'})
    Object.defineProperty(video, 'ended', {configurable:true, value:true})
    fireEvent.pause(video)
    expect(screen.getByRole('button', {name:'Pausar vídeo'})).toBeTruthy()
    fireEvent.ended(video)
    await screen.findByLabelText('Imagem 3 do vídeo original')
    expect(screen.getByRole('button', {name:'Reproduzir vídeo'}).textContent).toContain('Reproduzir do início')
    fireEvent.click(screen.getByRole('button', {name:'Reproduzir vídeo'}))
    await screen.findByRole('button', {name:'Pausar vídeo'})
    expect((screen.getByLabelText('Número da imagem') as HTMLInputElement).value).toBe('0')
    chooseExecution('tracking')
    await screen.findByRole('heading', {name:'Vídeo 14'})
    expect(screen.queryByRole('button', {name:'Pausar vídeo'})).toBeNull()
    delete (HTMLVideoElement.prototype as Partial<HTMLVideoElement>).requestVideoFrameCallback
    delete (HTMLVideoElement.prototype as Partial<HTMLVideoElement>).cancelVideoFrameCallback
  })
  it('shows measured negative metrics and advances the requested frame', async () => {
    const fetch = installFetch()
    render(<App />)
    await screen.findByText('-25,00%')
    await screen.findByLabelText('Imagem 0 do vídeo original')
    fireEvent.click(screen.getByRole('button', { name: 'Próxima imagem' }))
    await screen.findByLabelText('Imagem 1 do vídeo original')
    expect(fetch.mock.calls.some(call => String(call[0]).endsWith('/frames/1/image'))).toBe(true)
  })

  it('selects a trajectory and navigates to an error frame', async () => {
    installFetch()
    render(<App />)
    await screen.findByRole('button', { name: 'Selecionar trajetória 7' })
    fireEvent.click(screen.getByRole('button', { name: 'Selecionar trajetória 7' }))
    expect(await screen.findByRole('button', { name: 'Limpar seleção' })).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', { name: 'Comparação' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Ver imagem 2: Faltou uma detecção' }))
    await screen.findByLabelText('Imagem 2 do vídeo original')
  })

  it('clears old metrics when switching to an unevaluated run', async () => {
    const errors = vi.spyOn(console, 'error')
    installFetch()
    render(<App />)
    await screen.findByText('-25,00%')
    chooseExecution('tracking')
    await screen.findByRole('heading', {name:'Vídeo 14'})
    await waitFor(() => expect(screen.queryByText('-25,00%')).toBeNull())
    expect(await within(screen.getByRole('main')).findByText(/Sem avaliação/)).toBeTruthy()
    expect(errors).not.toHaveBeenCalled()
  })

  it('keeps a loading layout for a slow execution and offers a retry after an error', async () => {
    const fetch = installFetch()
    const fallback = fetch.getMockImplementation()!
    let release!: (value: Response) => void
    let failedOnce = false
    fetch.mockImplementation((input, init) => {
      if (String(input) === '/api/runs/tracking' && !failedOnce) {
        return new Promise<Response>(resolve => { release = resolve })
      }
      return fallback(input, init)
    })
    const {container} = render(<App />)
    await screen.findByText('-25,00%')
    fireEvent.click(screen.getByRole('tab', {name:'Resultados'}))
    chooseExecution('tracking')
    const panel = within(screen.getByRole('tabpanel', {name:'Resultados'}))
    expect(panel.getByRole('status').textContent).toBe('Carregando resultado da execução…')
    expect(panel.queryByText('-25,00%')).toBeNull()
    expect(container.querySelector('.execution-skeleton .skeleton-metrics')).toBeTruthy()
    expect(screen.queryByRole('link', {name:/Baixar pacote/})).toBeNull()

    failedOnce = true
    await act(async () => release(new Response(JSON.stringify({detail:'Arquivo temporariamente indisponível'}), {status:503})))
    expect(panel.getByRole('alert').textContent).toContain('Arquivo temporariamente indisponível')
    expect(container.querySelector('.execution-skeleton')).toBeNull()
    fireEvent.click(panel.getByRole('button', {name:'Tentar novamente'}))
    expect(await panel.findByRole('region', {name:'Resumo da execução'})).toBeTruthy()
    expect(panel.queryByText('Carregando resultado da execução…')).toBeNull()
  })

  it('explains changed video provenance while keeping saved metrics available', async () => {
    const warning = 'Vídeo original alterado em relação à execução. Métricas e trajetórias continuam disponíveis, sem sobreposição.'
    const fetch = installFetch({ ...info, video_available: false, video_error: warning })
    render(<App />)
    await screen.findByText('-25,00%')
    expect(await screen.findByText(warning)).toBeTruthy()
    expect(screen.queryByLabelText('Imagem 0 do vídeo original')).toBeNull()
    expect(fetch.mock.calls.some(call => String(call[0]).endsWith('/image'))).toBe(false)
  })

  it('explains the pipeline roles and distinguishes input from published observations', async () => {
    installFetch()
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', {name:'Método'}))
    fireEvent.click(await screen.findByRole('button', {name: /1. Entrada/}))
    const pipeline = within(screen.getByRole('region', {name:'Etapas da execução'}))
    expect(pipeline.getByText('Detecção')).toBeTruthy()
    expect(screen.getByText(/5 posições detectadas/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', {name: /2. Rastreamento/}))
    expect(pipeline.getAllByText(/Kalman/).length).toBeGreaterThan(0)
    expect(screen.getByText(/3 registros com ID/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', {name: /4. Inspeção/}))
    expect(screen.getByRole('tab', {name:'Método'}).getAttribute('aria-selected')).toBe('true')
    expect(pipeline.getByRole('button', {name:/Abrir visualização/})).toBeTruthy()
    fireEvent.click(screen.getByRole('tab', {name:'Resultados'}))
    expect(screen.getByRole('heading', {name: 'VISEM e resultado do rastreamento'})).toBeTruthy()
    expect(screen.getByText(/MOTA pode ser negativa/)).toBeTruthy()
  })

  it('navigates from timeline and localizes the selected missing reference', async () => {
    installFetch()
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', {name:'Resultados'}))
    fireEvent.click(await screen.findByRole('button', {name: /Imagens 2–2: 0 sem referência, 1 faltantes/}))
    expect(screen.getByRole('tab', {name:'Resultados'}).getAttribute('aria-selected')).toBe('true')
    const preview = screen.getByRole('dialog', {name:'Imagem 2'})
    expect(within(preview).getByRole('img', {name:'Quadro 2 do vídeo original'})).toBeTruthy()
    fireEvent.click(within(preview).getByRole('button', {name:'Abrir na visualização'}))
    await screen.findByLabelText('Imagem 2 do vídeo original')
    expect(screen.getByRole('tab', {name: 'Comparação'}).getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(screen.getByRole('tab', {name: 'Comparação'}))
    fireEvent.click(await screen.findByRole('button', {name: 'Ver imagem 2: Faltou uma detecção'}))
    expect(screen.getByText('O VISEM marcou uma posição; a saída não tem uma detecção correspondente nesta imagem.')).toBeTruthy()
    expect(screen.getByLabelText('Marcação VISEM deste caso')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', {name: 'Próxima imagem'}))
    await screen.findByLabelText('Imagem 3 do vídeo original')
    expect(screen.queryByLabelText('Marcação VISEM deste caso')).toBeNull()
    expect(screen.queryByText('O VISEM marcou uma posição; a saída não tem uma detecção correspondente nesta imagem.')).toBeNull()
  })

  it('clears evaluation-only inspection when switching runs', async () => {
    installFetch()
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', {name: 'Comparação'}))
    fireEvent.click(await screen.findByRole('button', {name: 'Ver imagem 2: Faltou uma detecção'}))
    await screen.findByLabelText('Marcação VISEM deste caso')
    chooseExecution('tracking')
    await screen.findByRole('heading', {name:'Vídeo 14'})
    expect(screen.queryByLabelText('Marcação VISEM deste caso')).toBeNull()
    expect(screen.queryByRole('button', {name: /Imagens 2–2:/})).toBeNull()
    fireEvent.click(screen.getByRole('tab', {name:'Método'}))
    fireEvent.click(screen.getByRole('button', {name: /3. Avaliação: Pendente/}))
    expect(screen.getByText(/A comparação com as marcações do VISEM ainda precisa ser calculada/)).toBeTruthy()
  })

  it('opens the peak frame of an aggregated interval rather than its first frame', async () => {
    const timeline = Array.from({length: 121}, (_,frame_id) => ({frame_id,
      FP: frame_id === 3 ? 2 : 0, FN: frame_id === 4 ? 7 : 0, IDSW: 0, Frag: 0}))
    installFetch({...info, frame_count: 121, timeline})
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', {name:'Resultados'}))
    fireEvent.click(await screen.findByRole('button', {name: /9 diferenças Ver imagem 4/}))
    fireEvent.click(screen.getByRole('button', {name:'Abrir na visualização'}))
    await screen.findByLabelText('Imagem 4 do vídeo original')
    expect((screen.getByRole('checkbox', {name:'Somente desta imagem 4'}) as HTMLInputElement).checked).toBe(true)
  })

  it('keeps the error list on the frame opened from the timeline', async () => {
    installFetch()
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', {name:'Resultados'}))
    fireEvent.click(await screen.findByRole('button', {name: /Imagens 2–2:/}))
    fireEvent.click(screen.getByRole('button', {name:'Abrir na visualização'}))
    expect((screen.getByRole('checkbox', {name:'Somente desta imagem 2'}) as HTMLInputElement).checked).toBe(true)
    await screen.findByRole('button', {name:'Ver imagem 2: Faltou uma detecção'})
    fireEvent.click(screen.getByRole('button', {name:'Próxima imagem'}))
    await screen.findByText('Nenhuma diferença neste filtro.')
    expect(screen.queryByRole('button', {name:'Ver imagem 2: Faltou uma detecção'})).toBeNull()
  })

  it.each(['start', 'select'])('resets current-frame pagination when navigating by trajectory (%s)', async action => {
    const rows = Array.from({length: 41}, (_, i) => ({event:'FN', frame_id:2, gt_id:`A${i}`,
      track_id:null, previous_track_id:null, iou:null, gt_box:[15,15,10,10], track_box:null}))
    const first = {...rows[0], frame_id:0}
    installFetch({...info, tracks:[...info.tracks,
      {track_id:8, first_frame:0, last_frame:1, observations:2, missing_frames:0}]}, url => {
      const query = new URL(url,'http://localhost').searchParams
      const items = query.get('frame_id') === '0' ? [first] : rows
      const offset = Number(query.get('offset') ?? '0')
      return {total:items.length, items:items.slice(offset,offset+40)}
    })
    render(<App />)
    fireEvent.click(await screen.findByRole('tab', {name:'Resultados'}))
    fireEvent.click(await screen.findByRole('button', {name:/Imagens 2–2:/}))
    fireEvent.click(screen.getByRole('button', {name:'Abrir na visualização'}))
    await screen.findByText('1–40 de 41')
    fireEvent.click(screen.getByRole('button', {name:'Próxima página de eventos'}))
    await screen.findByText('41–41 de 41')
    fireEvent.click(screen.getByRole('tab', {name:/Trajetórias/}))
    if (action === 'start') {
      fireEvent.click(screen.getByRole('button', {name:'Selecionar trajetória 7'}))
      fireEvent.click(screen.getByRole('button', {name:'Ir ao início da trajetória →'}))
    } else {
      fireEvent.click(screen.getByRole('button', {name:'Selecionar trajetória 8'}))
    }
    await screen.findByLabelText('Imagem 0 do vídeo original')
    fireEvent.click(screen.getByRole('tab', {name:'Comparação'}))
    await screen.findByRole('button', {name:'Ver imagem 0: Faltou uma detecção'})
    expect(screen.getByText('1–1 de 1')).toBeTruthy()
    expect(screen.queryByText('41–1 de 1')).toBeNull()
  })
})
