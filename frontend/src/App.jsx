import { useEffect, useMemo, useState } from 'react'
import FaultyTerminal from './components/FaultyTerminal'
import './App.css'

const RAW_API_URL = import.meta.env.VITE_API_URL?.trim() || ''
const CONFIG_ERROR = import.meta.env.PROD && !RAW_API_URL
  ? 'App configuration error: VITE_API_URL is missing in this production build.'
  : ''
const API_BASE = (RAW_API_URL || 'http://localhost:8000').replace(/\/$/, '')
const STORAGE_KEY = 'littlelink_codes_v1'
const OWNER_TOKEN_KEY = 'littlelink_owner_token_v1'

function generateSecureToken() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${crypto.randomUUID()}-${crypto.randomUUID()}`
  }
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    const bytes = new Uint8Array(32)
    crypto.getRandomValues(bytes)
    return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('')
  }
  return ''
}

function getOrCreateOwnerToken() {
  try {
    const existing = localStorage.getItem(OWNER_TOKEN_KEY)
    if (existing && existing.length >= 16) return existing
    const generated = generateSecureToken()
    if (!generated) return ''
    localStorage.setItem(OWNER_TOKEN_KEY, generated)
    return generated
  } catch {
    return ''
  }
}

function readSavedCodes() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.filter((code) => typeof code === 'string') : []
  } catch {
    return []
  }
}

function writeSavedCodes(codes) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(codes))
  } catch {
    // Ignore storage quota or privacy mode errors
  }
}

async function request(path, options = {}) {
  if (CONFIG_ERROR) {
    throw new Error(CONFIG_ERROR)
  }

  const ownerToken = getOrCreateOwnerToken()
  const headers = new Headers(options.headers || {})
  if (ownerToken) {
    headers.set('X-Owner-Token', ownerToken)
  }

  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  })
  const body = await response.json().catch(() => null)

  if (!response.ok) {
    const message = typeof body?.detail === 'string' ? body.detail : 'Something went wrong. Please try again.'
    const err = new Error(message)
    err.status = response.status
    throw err
  }

  return body
}

async function fetchUrlEntry(code) {
  try {
    const [detail, stats] = await Promise.all([
      request(`/api/urls/${encodeURIComponent(code)}`),
      request(`/api/urls/${encodeURIComponent(code)}/analytics`),
    ])
    return { status: 'ok', code, entry: { ...detail, click_count: stats.click_count } }
  } catch (err) {
    if (err?.status === 403 || err?.status === 404) {
      return { status: 'missing', code, entry: null }
    }
    return { status: 'error', code, entry: null }
  }
}

function shortLink(code) {
  return `${API_BASE}/${code}`
}

function formatDate(value) {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime())
    ? '—'
    : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date)
}

function getHost(value) {
  try {
    return new URL(value).hostname.replace(/^www\./, '')
  } catch {
    return value
  }
}

function LinkIcon({ small = false }) {
  return (
    <svg aria-hidden="true" className={small ? 'link-icon link-icon-small' : 'link-icon'} viewBox="0 0 24 24" fill="none">
      <path d="M10 13.5a4 4 0 0 0 5.66 0l3-3A4 4 0 0 0 13 4.84l-1.72 1.72M14 10.5a4 4 0 0 0-5.66 0l-3 3A4 4 0 0 0 11 19.16l1.72-1.72" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  )
}

function App() {
  const [urls, setUrls] = useState([])
  const [input, setInput] = useState('')
  const [selectedCode, setSelectedCode] = useState(null)
  const [analytics, setAnalytics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [now, setNow] = useState(() => Date.now())

  const selectedUrl = useMemo(
    () => urls.find((item) => item.short_url === selectedCode) || null,
    [urls, selectedCode],
  )

  async function loadSavedUrls() {
    if (CONFIG_ERROR) {
      setError(CONFIG_ERROR)
      setLoading(false)
      return
    }

    const savedCodes = readSavedCodes()
    if (!savedCodes.length) {
      setUrls([])
      setLoading(false)
      return
    }

    setError('')
    try {
      const results = await Promise.all(savedCodes.map((code) => fetchUrlEntry(code)))
      const validEntries = results.filter((r) => r.status === 'ok').map((r) => r.entry)
      const missingCodes = new Set(results.filter((r) => r.status === 'missing').map((r) => r.code))
      writeSavedCodes(savedCodes.filter((code) => !missingCodes.has(code)))
      setUrls(validEntries)
      if (results.some((r) => r.status === 'error')) {
        setError('Some saved links could not be refreshed right now.')
      }
    } catch (loadError) {
      setError(loadError.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let active = true

    async function init() {
      if (CONFIG_ERROR) {
        if (active) {
          setError(CONFIG_ERROR)
          setLoading(false)
        }
        return
      }

      const savedCodes = readSavedCodes()
      if (!savedCodes.length) {
        if (active) setLoading(false)
        return
      }

      try {
        const results = await Promise.all(savedCodes.map((code) => fetchUrlEntry(code)))
        if (!active) return
        const validEntries = results.filter((r) => r.status === 'ok').map((r) => r.entry)
        const missingCodes = new Set(results.filter((r) => r.status === 'missing').map((r) => r.code))
        writeSavedCodes(savedCodes.filter((code) => !missingCodes.has(code)))
        setUrls(validEntries)
        if (results.some((r) => r.status === 'error')) {
          setError('Some saved links could not be refreshed right now.')
        }
      } catch (loadError) {
        if (active) setError(loadError.message)
      } finally {
        if (active) setLoading(false)
      }
    }

    init()
    const timer = setInterval(() => setNow(Date.now()), 60_000)
    return () => {
      active = false
      clearInterval(timer)
    }
  }, [])

  useEffect(() => {
    if (!selectedCode) return

    let active = true
    Promise.all([
      request(`/api/urls/${encodeURIComponent(selectedCode)}`),
      request(`/api/urls/${encodeURIComponent(selectedCode)}/analytics`),
    ])
      .then(([detail, stats]) => {
        if (!active) return
        setNow(Date.now())
        setUrls((current) => current.map((item) => (
          item.short_url === selectedCode ? { ...item, ...detail, click_count: stats.click_count } : item
        )))
        setAnalytics(stats)
      })
      .catch((detailError) => {
        if (active) setError(detailError.message)
      })

    return () => {
      active = false
    }
  }, [selectedCode])

  const totalClicks = urls.reduce((total, item) => total + (item.click_count || 0), 0)
  const isExpired = (date) => Boolean(date && new Date(date).getTime() <= now)
  const activeCount = urls.filter((item) => !isExpired(item.expiration_date)).length
  const detailLoading = Boolean(selectedCode && !analytics && !error)

  async function handleCreate(event) {
    event.preventDefault()
    const value = input.trim()
    if (!value) return

    let originalUrl
    try {
      originalUrl = new URL(/^[a-zA-Z][a-zA-Z\d+.-]*:/.test(value) ? value : `https://${value}`)
      if (!['http:', 'https:'].includes(originalUrl.protocol)) throw new Error('Use an http or https link.')
    } catch (validationError) {
      setError(validationError.message || 'Enter a valid website address.')
      return
    }

    setCreating(true)
    setError('')
    setNotice('')
    setAnalytics(null)
    try {
      const created = await request('/api/shorten', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ original_url: originalUrl.href }),
      })
      setInput('')
      setNotice('Your short link is ready.')
      const updatedCodes = [
        created.short_url,
        ...readSavedCodes().filter((code) => code !== created.short_url),
      ]
      writeSavedCodes(updatedCodes)
      setSelectedCode(null)
      await loadSavedUrls()
      setSelectedCode(created.short_url)
    } catch (createError) {
      setError(createError.message)
    } finally {
      setCreating(false)
    }
  }

  async function copyLink(code) {
    try {
      await navigator.clipboard.writeText(shortLink(code))
      setNotice('Short link copied to clipboard.')
      setError('')
    } catch {
      setError('Could not access the clipboard. Copy the link directly instead.')
    }
  }

  async function handleDelete(code) {
    setError('')
    setNotice('')
    try {
      await request(`/api/urls/${encodeURIComponent(code)}`, { method: 'DELETE' })
      const updatedCodes = readSavedCodes().filter((item) => item !== code)
      writeSavedCodes(updatedCodes)
      setUrls((current) => current.filter((item) => item.short_url !== code))
      if (selectedCode === code) {
        setSelectedCode(null)
        setAnalytics(null)
      }
      setNotice('Short link deleted.')
    } catch (deleteError) {
      setError(deleteError.message)
    }
  }

  function openDetails(code) {
    setAnalytics(null)
    setError('')
    setSelectedCode(code)
  }

  return (
    <div className="page-root">
      <div className="terminal-bg" aria-hidden="true">
        <FaultyTerminal
          lightMode
          tint="#2e775e"
          glyphs="blocks"
          scale={1.35}
          digitSize={1.45}
          timeScale={0.09}
          brightness={0.62}
          glow={0.35}
          persistence={0.55}
          mouseReact
          mouseStrength={0.45}
          mouseGlow={0.75}
          scanlineIntensity={0.14}
          glitchAmount={0.25}
          flickerAmount={0.25}
          curvature={0.05}
          vignette={0.4}
          clickEffect="none"
        />
      </div>

      <div className="app-shell">
        <header className="topbar">
          <button className="brand" type="button" onClick={() => setSelectedCode(null)} aria-label="Go to overview">
            <span className="brand-mark"><LinkIcon small /></span>
            <span>littlelink<span className="brand-period">.</span></span>
          </button>
          <div className="topbar-right">
            <a className="topbar-link" href="#links">
              <LinkIcon small />
              <span>Your links</span>
            </a>
          </div>
        </header>

        <main>
          <section className="intro">
            <div className="intro-copy">
              <p className="eyebrow"><span className="eyebrow-line" /> A little link goes a long way</p>
              <h1>Make your links<br /><span>go further.</span></h1>
              <p className="intro-description">Shorten, share, and keep track of the links that matter.</p>
            </div>
            <div className="intro-art" aria-hidden="true">
              <span className="orbit orbit-one" />
              <span className="orbit orbit-two" />
              <span className="art-dot art-dot-one" />
              <span className="art-dot art-dot-two" />
              <span className="art-link"><LinkIcon /></span>
            </div>
          </section>

          <section className="create-section" aria-labelledby="create-heading">
            <div className="section-heading">
              <div>
                <p className="eyebrow">GET STARTED</p>
                <h2 id="create-heading">Create a short link</h2>
              </div>
              <span className="private-note"><span className="lock-icon" aria-hidden="true">●</span> Simple, fast, and free</span>
            </div>
            <form className="create-form" onSubmit={handleCreate}>
              <label className="sr-only" htmlFor="url-input">Paste a long URL</label>
              <span className="input-icon"><LinkIcon small /></span>
              <input
                id="url-input"
                type="text"
                inputMode="url"
                placeholder="Paste your long URL here..."
                value={input}
                onChange={(event) => {
                  setInput(event.target.value)
                  setError('')
                  setNotice('')
                }}
                required
              />
              <button type="submit" className="create-button" disabled={creating}>
                {creating ? 'Creating…' : 'Create link'} <span aria-hidden="true">↗</span>
              </button>
            </form>
            {error && <p className="message message-error" role="alert">{error}</p>}
            {notice && !error && <p className="message message-success" role="status">{notice}</p>}
          </section>

          <section className="links-section" id="links" aria-labelledby="links-heading">
            <div className="section-heading links-heading">
              <div>
                <p className="eyebrow">YOUR WORKSPACE</p>
                <h2 id="links-heading">{selectedUrl ? 'Link analytics' : 'Your recent links'}</h2>
              </div>
              {selectedUrl ? (
                <button className="back-button" type="button" onClick={() => setSelectedCode(null)}>
                  <span aria-hidden="true">←</span> All links
                </button>
              ) : null}
            </div>

            {selectedUrl ? (
              <div className="detail-bento">
                <article className="bento-tile bento-destination">
                  <div className="detail-title-row">
                    <span className="site-avatar site-avatar-lg">{getHost(selectedUrl.original_url).charAt(0).toUpperCase()}</span>
                    <div className="detail-title">
                      <span className="field-label">DESTINATION</span>
                      <h3>{getHost(selectedUrl.original_url)}</h3>
                      <p className="truncate">{selectedUrl.original_url}</p>
                    </div>
                    <span className={`link-status ${isExpired(selectedUrl.expiration_date) ? 'expired' : ''}`}>
                      <span /> {isExpired(selectedUrl.expiration_date) ? 'Expired' : 'Active'}
                    </span>
                  </div>
                </article>

                <aside className="bento-tile bento-clicks">
                  <div className="bento-clicks-top">
                    <span className="field-label">TOTAL CLICKS</span>
                    <span className="bento-badge">Live</span>
                  </div>
                  <strong>{detailLoading ? '—' : (analytics?.click_count ?? selectedUrl.click_count ?? 0).toLocaleString()}</strong>
                  <div className="click-sparkline" aria-hidden="true"><i /><i /><i /><i /><i /><i /><i /></div>
                  <span className="analytics-footnote">Visits recorded in real time</span>
                </aside>

                <div className="bento-tile bento-shortlink">
                  <div className="short-link-copy">
                    <span className="field-label">SHORT LINK</span>
                    <a href={shortLink(selectedUrl.short_url)} target="_blank" rel="noreferrer">{shortLink(selectedUrl.short_url)}</a>
                  </div>
                  <div className="shortlink-actions">
                    <button type="button" className="copy-button" onClick={() => copyLink(selectedUrl.short_url)}>Copy link</button>
                    <button type="button" className="delete-button" onClick={() => handleDelete(selectedUrl.short_url)}>Delete</button>
                  </div>
                </div>

                <div className="bento-meta-row">
                  <div className="bento-tile bento-meta-tile"><span className="field-label">CREATED</span><strong>{formatDate(selectedUrl.created_at)}</strong></div>
                  <div className="bento-tile bento-meta-tile"><span className="field-label">EXPIRES</span><strong>{formatDate(selectedUrl.expiration_date)}</strong></div>
                  <div className="bento-tile bento-meta-tile"><span className="field-label">LAST VISITED</span><strong>{detailLoading ? 'Loading…' : formatDate(analytics?.last_accessed)}</strong></div>
                  <div className="bento-tile bento-meta-tile"><span className="field-label">LOCATION</span><strong>{detailLoading ? 'Loading…' : analytics?.geo_location || 'Not available'}</strong></div>
                </div>
              </div>
            ) : loading ? (
              <div className="empty-panel"><span className="loading-mark" /> Loading your links…</div>
            ) : urls.length ? (
              <>
                <div className="bento-stats-grid" aria-label="Workspace analytics summary">
                  <div className="bento-tile bento-stat-tile">
                    <span className="stat-label">LINKS CREATED</span>
                    <strong>{urls.length.toLocaleString()}</strong>
                    <span className="stat-sub">Saved in this browser</span>
                  </div>
                  <div className="bento-tile bento-stat-tile bento-stat-highlight">
                    <span className="stat-label">TOTAL CLICKS</span>
                    <strong>{totalClicks.toLocaleString()}</strong>
                    <span className="stat-sub">Across all active links</span>
                  </div>
                  <div className="bento-tile bento-stat-tile">
                    <span className="stat-label">ACTIVE LINKS</span>
                    <strong>{activeCount.toLocaleString()}</strong>
                    <span className="stat-sub">Ready to redirect</span>
                  </div>
                </div>

                <div className="url-list">
                  {urls.map((item, index) => (
                    <article className="url-card" key={item.id} style={{ '--stagger': index }}>
                      <span className="site-avatar">{getHost(item.original_url).charAt(0).toUpperCase()}</span>
                      <button className="url-card-main" type="button" onClick={() => openDetails(item.short_url)}>
                        <strong>{getHost(item.original_url)}</strong>
                        <span className="truncate">{item.original_url}</span>
                      </button>
                      <a className="url-card-short" href={shortLink(item.short_url)} target="_blank" rel="noreferrer">
                        <LinkIcon small /> {shortLink(item.short_url)}
                      </a>
                      <span className="card-clicks"><strong>{(item.click_count || 0).toLocaleString()}</strong><span>clicks</span></span>
                      <button className="icon-button" type="button" onClick={() => copyLink(item.short_url)} aria-label={`Copy short link for ${getHost(item.original_url)}`}>
                        <svg aria-hidden="true" viewBox="0 0 20 20" fill="none"><rect x="7" y="7" width="9" height="10" rx="1.5" stroke="currentColor" strokeWidth="1.5" /><path d="M13 7V4.5A1.5 1.5 0 0 0 11.5 3h-7A1.5 1.5 0 0 0 3 4.5v8A1.5 1.5 0 0 0 4.5 14H7" stroke="currentColor" strokeWidth="1.5" /></svg>
                      </button>
                      <button className="icon-button icon-button-danger" type="button" onClick={() => handleDelete(item.short_url)} aria-label={`Delete short link for ${getHost(item.original_url)}`}>
                        <svg aria-hidden="true" viewBox="0 0 20 20" fill="none"><path d="M4.5 5.5h11M8 5.5V4a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1.5M6.5 5.5l.6 10a1 1 0 0 0 1 .9h3.8a1 1 0 0 0 1-.9l.6-10" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" /></svg>
                      </button>
                    </article>
                  ))}
                </div>
              </>
            ) : (
              <div className="empty-panel">
                <span className="empty-link-mark"><LinkIcon /></span>
                <strong>No links just yet</strong>
                <p>Your shortened links will show up here.</p>
              </div>
            )}
          </section>
        </main>

        <footer className="footer"><span>Fast, clean link shortening.</span><span>Small links. Big destinations.</span></footer>
      </div>
    </div>
  )
}

export default App
