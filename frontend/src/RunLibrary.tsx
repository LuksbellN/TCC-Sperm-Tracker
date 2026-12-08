import { memo, useEffect, useId, useRef, useState } from 'react'
const icons = {
  library: 'M3 5h18v14H3zM9 5v14',
  video: 'M3 6h18v12H3zM10 9l5 3-5 3z',
  search: 'M15.5 15.5 21 21M17 10.5a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0Z',
  reload: 'M20 7v5h-5M4 17v-5h5m-4.2-2a7.5 7.5 0 0 1 12.7-3.4L20 12m-16 0 2.5 5.4A7.5 7.5 0 0 0 19.2 14',
  plus: 'M12 5v14M5 12h14',
  close: 'm6 6 12 12M18 6 6 18',
  check: 'm5 12 4 4L19 6',
}

export function LibraryIcon({ name }: { name: keyof typeof icons }) {
  return <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={icons[name]}/></svg>
}

type LibraryProps = {
  videos: string[]
  selected: string
  loading: boolean
  error: string
  onSelect: (video: string) => void
  onRefresh: () => void
  onClose?: () => void
}

export default memo(function RunLibrary({ videos, selected, loading, error, onSelect, onRefresh, onClose }: LibraryProps) {
  const title = useId()
  const dialog = useRef<HTMLDialogElement>(null)
  const [query, setQuery] = useState('')
  const search = query.trim().normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()
  const visible = videos.filter(video => `video ${video}`.includes(search))

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    element.showModal()
    return () => element.close()
  }, [])

  const content = <>
    <div className="library-header">
      <div><h2 id={title}>Biblioteca de vídeos</h2><p>{videos.length} {videos.length === 1 ? 'vídeo' : 'vídeos'}</p></div>
      <button type="button" className="library-icon-button"
        aria-label={onClose ? 'Fechar biblioteca' : 'Atualizar vídeos'}
        onClick={onClose ?? onRefresh}><LibraryIcon name={onClose ? 'close' : 'reload'}/></button>
    </div>
    <label className="library-search">
      <LibraryIcon name="search"/>
      <span className="sr-only">Buscar vídeos</span>
      <input type="search" placeholder="Buscar por número" value={query} onChange={event => setQuery(event.target.value)}/>
    </label>
    <div className="library-body" aria-busy={loading}>
      {error && <p className="library-empty" role="alert">{error}</p>}
      {!visible.length && <p className="library-empty" role="status">{loading ? 'Carregando vídeos…' : 'Nenhum vídeo encontrado.'}</p>}
      <ul className="library-groups" aria-label="Vídeos disponíveis">{visible.map(video => <li key={video}>
        <button type="button" className="library-video" aria-current={selected === video ? 'true' : undefined}
          onClick={() => onSelect(video)}>
          <LibraryIcon name="video"/><strong>Vídeo {video}</strong>
          {selected === video && <LibraryIcon name="check"/>}
        </button>
      </li>)}</ul>
    </div>
  </>

  if (onClose) return <dialog ref={dialog} className="library-sheet" aria-labelledby={title}
    onKeyDown={event => { if (event.key === 'Escape') {event.preventDefault(); onClose()} }}
    onCancel={event => {event.preventDefault(); onClose()}}>{content}</dialog>
  return <aside className="run-library" aria-labelledby={title}>{content}</aside>
})
