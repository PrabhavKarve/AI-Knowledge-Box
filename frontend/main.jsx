import React, {useEffect, useRef, useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Layers, FileText, Link2, Plus, ArrowUp, Sparkles, Search, Inbox, Bookmark, ExternalLink, CornerDownLeft, CircleAlert} from 'lucide-react'
import './style.css'

async function api(path, body) {
  const response = await fetch('/'+path, body ? {
    method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)
  } : {})
  const data = await response.json()
  if (!response.ok) throw Error(data.error?.message || 'Request failed')
  return data
}

function ErrorLine({message}) {
  return message && <p role="alert"><CircleAlert size={16}/> {message}</p>
}

function Saved({items, selected, open, filter, setFilter}) {
  const visible = items.filter(x => [x.title,x.url,x.content].join(' ').toLowerCase().includes(filter.toLowerCase()))
  return <aside>
    <h2><Inbox/> Saved <small>{items.length}</small></h2>
    <label className="filter"><Search/><input type="search" placeholder="Find an item" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
    <div className="list">
      {visible.map(item=><button key={item.id} className={selected===item.id?'active':''} onClick={()=>open(item)}>
        {item.url?<Link2/>:<FileText/>}
        <span><strong>{item.title}</strong><small>{!item.chunks?'Needs indexing':item.url?'Website':'Note'} · {new Date(item.created_at).toLocaleDateString(undefined,{month:'short',day:'numeric'})}</small></span>
      </button>)}
      {!visible.length && <div className="empty"><Bookmark/>{items.length?'No matching items':'Your saved notes and links will appear here.'}</div>}
    </div>
    <footer>Saved locally on the server</footer>
  </aside>
}

function Workspace({selection, setSelection, saved, retry, status}) {
  const [type, setType] = useState('note')
  const [drafts, setDrafts] = useState({note:'',url:''})
  const [title,setTitle] = useState('')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const item = selection?.item
  const content = drafts[type]
  const note = type==='note'
  function edit(next) {
    setType(next)
    setSelection(null)
    setError('')
  }
  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await api('ingest?defer_index=true',{type,content:note&&!content.trim()?title:content,title:note?title:''})
      setDrafts({...drafts,[type]:''})
      if(note) setTitle('')
      saved(result)
    } catch(e) { setError(e.message) }
    finally {setBusy(false)}
  }
  const offset = selection?.snippet ? item.content.indexOf(selection.snippet) : -1
  const end = offset + (selection?.snippet?.length || 0)
  useEffect(()=>{document.querySelector('mark')?.scrollIntoView({block:'center'})},[selection])
  return <section>
    <nav>
      <button disabled={busy} className={!item&&note?'active':''} onClick={()=>edit('note')}><Plus/>New note</button>
      <button disabled={busy} className={!item&&!note?'active':''} onClick={()=>edit('url')}><Link2/>Add URL</button>
    </nav>
    {item ? <article key={item.id}>
      <label>{item.url?'Website':'Saved note'} · {item.chunks ? item.chunks+' '+(item.chunks===1?'chunk':'chunks') : 'Saved locally'}</label>
      {!item.chunks && <div>
        <p>{status==='busy'?'Indexing for search...':'Saved. Index this item to use it in answers.'}</p>
        {status!=='busy' && <><ErrorLine message={status}/><button className="primary" onClick={()=>retry(item)}>Retry indexing</button></>}
      </div>}
      <h1>{item.title}</h1>
      {item.url && <a href={item.url} target="_blank" rel="noreferrer">{item.url} <ExternalLink/></a>}
      <p>{offset<0?item.content:<>{item.content.slice(0,offset)}<mark>{selection.snippet}</mark>{item.content.slice(end)}</>}</p>
    </article> :
    <form className="editor" onSubmit={submit}>
      <label>{note?'New note':'New website'}</label>
      {note ? <>
        <input className="title" placeholder="Untitled note" aria-label="Optional title" maxLength={160} value={title} onChange={e=>setTitle(e.target.value)} disabled={busy}/>
        <textarea placeholder="Start writing or paste your text here…" maxLength={50000} value={content} disabled={busy} onChange={e=>setDrafts({...drafts,note:e.target.value})}/>
      </> : <>
        <h1>Save a web page</h1>
        <input type="url" className="url" placeholder="https://example.com/article" value={content} disabled={busy} onChange={e=>setDrafts({...drafts,url:e.target.value})}/>
        <p>Folio extracts readable text from public pages and makes it searchable.</p>
      </>}
      <div className="actions"><ErrorLine message={error}/>
        <div>{note && <small>{content.length.toLocaleString()} / 50,000</small>}
        <button className="primary" disabled={(!content.trim()&&!(note&&title.trim()))||busy}><Bookmark/>{busy?'Saving…':note?'Save note':'Save URL'}</button></div>
      </div>
    </form>}
  </section>
}

function Assistant({openSource}) {
  const [turns,setTurns] = useState([])
  const [question,setQuestion] = useState('')
  const [busy,setBusy] = useState(false)
  const bottom = useRef()
  useEffect(()=>{bottom.current?.scrollIntoView({block:'nearest'})},[turns])
  async function ask(e) {
    e.preventDefault()
    if(busy || !question.trim()) return
    setBusy(true)
    setQuestion('')
    setTurns([...turns,{question}])
    try {
      const result = await api('query',{question})
      setTurns([...turns,{question,...result}])
    } catch(e) {
      setTurns([...turns,{question,error:e.message}])
      setQuestion(question)
    } finally {setBusy(false)}
  }
  return <section className="chat">
    <h2><Sparkles/> Ask Folio</h2>
    <div className="history">
      {!turns.length && <div className="intro"><Sparkles/><h3>Ask your library</h3>
        <p>Get answers with sources from all your saved notes and links.</p>
        {['What are the key takeaways?', 'Which topics come up most often?'].map(q=>
          <button key={q} onClick={()=>setQuestion(q)}>{q}<CornerDownLeft/></button>)}
      </div>}
      {turns.map(({question,answer,sources,error},i)=><div key={i}>
        <p className="bubble">{question}</p>
        <ErrorLine message={error}/>
        {!error && <p>{answer||'Searching your library…'}</p>}
        {sources?.map((s,j)=><button className="source" key={j} onClick={()=>openSource(s)}>
          <strong>[{j+1}] {s.title} · Chunk {s.chunk}</strong><span>{s.snippet}</span>
        </button>)}
      </div>)}
      <div ref={bottom}/>
    </div>
    <form onSubmit={ask}>
      <textarea placeholder="Ask a question…" value={question} maxLength={1000} disabled={busy}
        onChange={e=>setQuestion(e.target.value)} onKeyDown={e=>{
          if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing) {e.preventDefault();e.target.form.requestSubmit()}
        }}/>
      <button className="primary" aria-label="Ask" disabled={busy||!question.trim()}><ArrowUp/></button>
    </form>
    <footer>Each question searches all saved items independently.</footer>
  </section>
}

function App() {
  const [items,setItems] = useState([])
  const [selection,setSelection] = useState(null)
  const [error,setError] = useState('')
  const [filter,setFilter] = useState('')
  const [progress,setProgress] = useState({})
  useEffect(()=>{
    api('items').then(rows=>setItems(old=>{
      const ids = new Set(old.map(x=>x.id))
      return [...old,...rows.filter(x=>!ids.has(x.id))]
    })).catch(e=>setError(e.message))
  },[])
  async function retry(item) {
    const id = item.id
    setProgress(old=>({...old,[id]:'busy'}))
    try {
      const indexed = await api('items/'+id+'/index',{})
      setItems(old=>old.map(x=>x.id===id?indexed:x))
      setSelection(old=>old?.item.id===id?{...old,item:indexed}:old)
      setProgress(old=>({...old,[id]:null}))
    } catch(e) {setProgress(old=>({...old,[id]:e.message}))}
  }
  function saved(item) {
    setFilter('')
    setItems(old=>[item,...old.filter(x=>x.id!==item.id)])
    open(item)
    document.querySelector('.list').scrollTop=0
    if(!item.chunks) retry(item)
  }
  function open(item,snippet) {
    if(!item) return setError('Source unavailable. Refresh to reload the library.')
    setSelection({item,snippet})
    if(innerWidth<=800) document.querySelector('main > section').scrollIntoView()
  }
  return <>
    <header><Layers/> Folio <span>Knowledge Inbox</span></header>
    <ErrorLine message={error}/>
    <main>
      <Saved filter={filter} setFilter={setFilter} items={items} selected={selection?.item.id} open={open}/>
      <Workspace selection={selection} setSelection={setSelection} saved={saved} retry={retry} status={progress[selection?.item.id]}/>
      <Assistant openSource={s=>open(items.find(x=>x.id===s.item_id),s.snippet)}/>
    </main>
  </>
}

createRoot(document.getElementById('root')).render(<App/>)
