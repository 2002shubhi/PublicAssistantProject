import { FormEvent, useEffect, useMemo, useState } from 'react'

type Language = 'en' | 'hi'
type Localized = { en: string; hi?: string }
type Source = { source_id: string; title: string; url: string; authority: string; retrieved_at: string; verification_status: string }
type Scheme = {
  id: string
  status: string
  name: Localized
  summary: Localized
  category: 'health' | 'agriculture' | 'social'
  department: string
  benefits: Localized[]
  unresolved_conditions: Localized[]
  sources: Source[]
}
type ChatCitation = { source_id: string; title: string; url: string; authority: string; retrieved_at: string; verification_status: string }
type ChatTurn = { role: 'user' | 'assistant'; content: string; citations?: ChatCitation[] }
type ChatResponse = { answer: string; citations: ChatCitation[]; scheme_ids: string[]; profile: Partial<Profile>; changed_fields: string[]; screening_results: Result[]; follow_up_fields: string[] }

type Result = {
  scheme_id: string
  scheme_name: string
  decision: 'potentially_eligible' | 'likely_ineligible' | 'insufficient_information'
  scheme_status: 'verified' | 'needs_review' | 'draft' | 'retired'
  relevance?: 'relevant_unverified' | 'probably_not_relevant' | 'more_information_required'
  missing_fields: string[]
  benefits: string[]
  required_documents: string[]
  application_url: string
  sources: Source[]
  disclaimer: string
}

type Profile = {
  resident_state: string
  is_farmer?: boolean
  owns_or_leases_agricultural_land?: boolean
  has_irrigation_source?: boolean
  is_pregnant?: boolean
  has_disability?: boolean
  is_widowed?: boolean
  gender?: string
  age?: number
  household_has_lpg_connection?: boolean
  is_poor_household?: boolean
  has_participating_bank_account?: boolean
  is_street_vendor?: boolean
  has_vendor_certificate_or_lor?: boolean
  agricultural_land_hectares?: number
  irrigated_land_hectares?: number
  farm_pond_capacity_m3?: number
  fencing_group_farmers?: number
  fencing_group_land_hectares?: number
  diggi_capacity_litres?: number
  is_in_canal_command_area?: boolean
  uses_required_micro_irrigation?: boolean
  micro_irrigation_component?: string
  received_sprinkler_subsidy_within_7_years?: boolean
  machinery_is_tractor_driven?: boolean
  tractor_registered_to_applicant?: boolean
  received_same_machinery_subsidy_within_3_years?: boolean
  has_agricultural_electricity_connection?: boolean
  solar_pump_requested_hp?: number
}

const API = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'
const copy = {
  en: { language: 'Language', title: 'Find Rajasthan and national schemes worth checking', askTitle: 'Ask what may apply to you', ask: 'Ask', record: 'Record question', stop: 'Stop recording', speak: 'Listen', clear: 'Clear chat', placeholder: 'Ask in English, Hindi, or Hinglish', unavailable: 'Speech service is unavailable' },
  hi: { language: 'भाषा', title: 'राजस्थान और राष्ट्रीय योजनाएँ खोजें', askTitle: 'पूछें कि आपके लिए क्या लागू हो सकता है', ask: 'पूछें', record: 'प्रश्न बोलें', stop: 'रिकॉर्डिंग रोकें', speak: 'सुनें', clear: 'चैट साफ़ करें', placeholder: 'हिंदी, अंग्रेज़ी या हिंग्लिश में पूछें', unavailable: 'वाक् सेवा उपलब्ध नहीं है' },
} as const
const labels: Record<string, string> = {
  potentially_eligible: 'Potential match',
  likely_ineligible: 'Likely not a match',
  insufficient_information: 'More information needed',
}

export default function App() {
  const [language, setLanguage] = useState<Language>(() => (sessionStorage.getItem('language') as Language) || 'en')
  const t = copy[language]
  const localize = (value: Localized) => language === 'hi' && value.hi ? value.hi : value.en
  const [schemes, setSchemes] = useState<Scheme[]>([])
  const [results, setResults] = useState<Result[]>([])
  const [error, setError] = useState('')
  const [category, setCategory] = useState<'all' | 'health' | 'agriculture' | 'social'>('all')
  const [profile, setProfile] = useState<Profile>({ resident_state: 'Rajasthan' })
  const [chatTurns, setChatTurns] = useState<ChatTurn[]>([])
  const [chatQuestion, setChatQuestion] = useState('')
  const [chatLoading, setChatLoading] = useState(false)
  const [chatError, setChatError] = useState('')
  const [chatProfile, setChatProfile] = useState<Partial<Profile>>({})
  const [chatResults, setChatResults] = useState<Result[]>([])
  const [chatFollowUps, setChatFollowUps] = useState<string[]>([])
  const [recording, setRecording] = useState(false)
  const [recorder, setRecorder] = useState<MediaRecorder | null>(null)

  useEffect(() => { sessionStorage.setItem('language', language) }, [language])

  useEffect(() => {
    fetch(`${API}/api/schemes`)
      .then((response) => {
        if (!response.ok) throw new Error('Could not load schemes')
        return response.json()
      })
      .then(setSchemes)
      .catch((reason) => setError(reason.message))
  }, [])

  const visibleSchemes = useMemo(
    () => schemes.filter((scheme) => category === 'all' || scheme.category === category),
    [schemes, category],
  )

  const setBoolean = (field: keyof Profile, value: string) => {
    setProfile((current) => ({ ...current, [field]: value === '' ? undefined : value === 'true' }))
  }

  async function screen(event: FormEvent) {
    event.preventDefault()
    setError('')
    try {
      const response = await fetch(`${API}/api/screen`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ profile, categories: category === 'all' ? null : [category], language }),
      })
      if (!response.ok) {
        setError('Screening request failed. Please check your answers and try again.')
        return
      }
      setResults(await response.json())
    } catch {
      // network error: the API server is probably not running
      setError('Could not reach the server. Please make sure the API is running and try again.')
    }
  }

  async function askChat(event: FormEvent) {
    event.preventDefault()
    const question = chatQuestion.trim()
    if (!question || chatLoading) return
    const priorHistory = chatTurns.slice(-6).map(({ role, content }) => ({ role, content }))
    setChatTurns((current) => [...current, { role: 'user', content: question }])
    setChatQuestion('')
    setChatLoading(true)
    setChatError('')
    try {
      const response = await fetch(`${API}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, history: priorHistory, profile: chatProfile, language }),
      })
      if (!response.ok) throw new Error('Scheme chat is temporarily unavailable')
      const data = await response.json() as ChatResponse
      setChatTurns((current) => [...current, { role: 'assistant', content: data.answer, citations: data.citations }])
      setChatProfile(data.profile)
      setChatResults(data.screening_results)
      setChatFollowUps(data.follow_up_fields)
    } catch (reason) {
      setChatError(reason instanceof Error ? reason.message : 'Scheme chat is temporarily unavailable')
    } finally {
      setChatLoading(false)
    }
  }


  async function toggleRecording() {
    if (recording && recorder) { recorder.stop(); setRecording(false); return }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
      const chunks: Blob[] = []
      const next = new MediaRecorder(stream)
      next.ondataavailable = (event) => chunks.push(event.data)
      next.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop())
        const blob = new Blob(chunks, { type: next.mimeType || 'audio/webm' })
        const form = new FormData(); form.append('audio', blob, 'question.webm'); form.append('language', language)
        try {
          const response = await fetch(`${API}/api/speech/transcribe`, { method: 'POST', body: form })
          if (!response.ok) { setChatError(t.unavailable); return }
          setChatQuestion((await response.json()).transcript)
        } catch { setChatError(t.unavailable) }
      }
      next.start(); setRecorder(next); setRecording(true)
    } catch { setChatError(t.unavailable) }
  }

  async function speak(text: string) {
    const form = new FormData(); form.append('text', text); form.append('language', language)
    try {
      const response = await fetch(`${API}/api/speech/synthesize`, { method: 'POST', body: form })
      if (!response.ok) { setChatError(t.unavailable); return }
      const url = URL.createObjectURL(await response.blob()); const audio = new Audio(url); audio.onended = () => URL.revokeObjectURL(url); await audio.play()
    } catch { setChatError(t.unavailable) }
  }

  return (
    <>
      <header className="hero">
        <div className="shell">
          <label className="language-select">{t.language}<select value={language} onChange={(event) => setLanguage(event.target.value as Language)}><option value="en">English</option><option value="hi">हिंदी</option></select></label>
          <p className="eyebrow">Source-backed demonstration</p>
          <h1>{t.title}</h1>
          <p className="lede">A preliminary health, agriculture, and social scheme navigator that explains what is known, what is missing, and where to verify or apply.</p>
          <div className="notice"><strong>Not an official eligibility decision.</strong> Use synthetic information only. Never enter Aadhaar, Jan Aadhaar, or upload personal documents.</div>
        </div>
      </header>

      <main className="shell layout">
        <section className="panel form-panel">
          <p className="eyebrow dark">Guided screening</p>
          <h2>Tell us only what the selected schemes need</h2>
          <form onSubmit={screen}>
            <label>Scheme area
              <select value={category} onChange={(event) => setCategory(event.target.value as typeof category)}>
                <option value="all">All scheme areas</option><option value="health">Health and social-health</option><option value="agriculture">Agriculture and water</option><option value="social">Social welfare and livelihoods</option>
              </select>
            </label>
            <label>State
              <select value={profile.resident_state} onChange={(event) => setProfile({ ...profile, resident_state: event.target.value })}>
                <option>Rajasthan</option><option>Other</option>
              </select>
            </label>
            {(category === 'all' || category === 'agriculture') && <>
              <BooleanField label="Are you a farmer?" value={profile.is_farmer} onChange={(v) => setBoolean('is_farmer', v)} />
              <BooleanField label="Do you own or lease agricultural land?" value={profile.owns_or_leases_agricultural_land} onChange={(v) => setBoolean('owns_or_leases_agricultural_land', v)} />
              <BooleanField label="Do you have an irrigation source?" value={profile.has_irrigation_source} onChange={(v) => setBoolean('has_irrigation_source', v)} />
              <NumberField label="Agricultural land owned (hectares)" value={profile.agricultural_land_hectares} onChange={(value) => setProfile({ ...profile, agricultural_land_hectares: value })} />
              <NumberField label="Irrigated land (hectares)" value={profile.irrigated_land_hectares} onChange={(value) => setProfile({ ...profile, irrigated_land_hectares: value })} />
              <NumberField label="Farm pond capacity (m³)" value={profile.farm_pond_capacity_m3} onChange={(value) => setProfile({ ...profile, farm_pond_capacity_m3: value })} />
              <NumberField label="Farmers in fencing group" value={profile.fencing_group_farmers} onChange={(value) => setProfile({ ...profile, fencing_group_farmers: value })} />
              <NumberField label="Fencing group land (hectares)" value={profile.fencing_group_land_hectares} onChange={(value) => setProfile({ ...profile, fencing_group_land_hectares: value })} />
              <NumberField label="Diggi capacity (litres)" value={profile.diggi_capacity_litres} onChange={(value) => setProfile({ ...profile, diggi_capacity_litres: value })} />
              <BooleanField label="Is the diggi in a canal command area?" value={profile.is_in_canal_command_area} onChange={(v) => setBoolean('is_in_canal_command_area', v)} />
              <BooleanField label="Will you use required drip/sprinkler irrigation?" value={profile.uses_required_micro_irrigation} onChange={(v) => setBoolean('uses_required_micro_irrigation', v)} />
              <label>Micro-irrigation component<select value={profile.micro_irrigation_component ?? ''} onChange={(event) => setProfile({ ...profile, micro_irrigation_component: event.target.value || undefined })}><option value="">Unknown / skip</option><option value="drip">Drip</option><option value="sprinkler">Sprinkler</option></select></label>
              <BooleanField label="Sprinkler subsidy in the last seven years?" value={profile.received_sprinkler_subsidy_within_7_years} onChange={(v) => setBoolean('received_sprinkler_subsidy_within_7_years', v)} />
              <BooleanField label="Is requested machinery tractor-driven?" value={profile.machinery_is_tractor_driven} onChange={(v) => setBoolean('machinery_is_tractor_driven', v)} />
              <BooleanField label="Is the tractor registered to you?" value={profile.tractor_registered_to_applicant} onChange={(v) => setBoolean('tractor_registered_to_applicant', v)} />
              <BooleanField label="Same machinery subsidy in last three years?" value={profile.received_same_machinery_subsidy_within_3_years} onChange={(v) => setBoolean('received_same_machinery_subsidy_within_3_years', v)} />
              <BooleanField label="Do you have an agricultural electricity connection?" value={profile.has_agricultural_electricity_connection} onChange={(v) => setBoolean('has_agricultural_electricity_connection', v)} />
              <label>Requested solar-pump HP<select value={profile.solar_pump_requested_hp ?? ''} onChange={(event) => setProfile({ ...profile, solar_pump_requested_hp: event.target.value === '' ? undefined : Number(event.target.value) })}><option value="">Unknown / skip</option><option value="3">3 HP</option><option value="5">5 HP</option><option value="7.5">7.5 HP</option><option value="10">10 HP</option></select></label>
            </>}
            {(category === 'all' || category === 'health') && <>
              <BooleanField label="Are you currently pregnant?" value={profile.is_pregnant} onChange={(v) => setBoolean('is_pregnant', v)} />
              <BooleanField label="Do you have a disability?" value={profile.has_disability} onChange={(v) => setBoolean('has_disability', v)} />
              <BooleanField label="Are you widowed?" value={profile.is_widowed} onChange={(v) => setBoolean('is_widowed', v)} />
              <label>Gender, if relevant
                <select value={profile.gender ?? ''} onChange={(event) => setProfile({ ...profile, gender: event.target.value || undefined })}>
                  <option value="">Prefer not to answer / unknown</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option>
                </select>
              </label>
            </>}
            {(category === 'all' || category === 'social') && <>
              <label>Age, if relevant
                <input type="number" min="0" max="125" value={profile.age ?? ''} onChange={(event) => setProfile({ ...profile, age: event.target.value === '' ? undefined : Number(event.target.value) })} />
              </label>
              {category === 'social' && <label>Gender, if relevant
                <select value={profile.gender ?? ''} onChange={(event) => setProfile({ ...profile, gender: event.target.value || undefined })}>
                  <option value="">Prefer not to answer / unknown</option><option value="female">Female</option><option value="male">Male</option><option value="other">Other</option>
                </select>
              </label>}
              <BooleanField label="Does your household already have an OMC LPG connection?" value={profile.household_has_lpg_connection} onChange={(v) => setBoolean('household_has_lpg_connection', v)} />
              <BooleanField label="Can you submit the prescribed poor/deprived-household declaration?" value={profile.is_poor_household} onChange={(v) => setBoolean('is_poor_household', v)} />
              <BooleanField label="Do you have an account at a participating bank or post office?" value={profile.has_participating_bank_account} onChange={(v) => setBoolean('has_participating_bank_account', v)} />
              <BooleanField label="Are you a street vendor or hawker?" value={profile.is_street_vendor} onChange={(v) => setBoolean('is_street_vendor', v)} />
              <BooleanField label="Do you have a Certificate of Vending, vendor ID, or approved Letter of Recommendation?" value={profile.has_vendor_certificate_or_lor} onChange={(v) => setBoolean('has_vendor_certificate_or_lor', v)} />
            </>}
            <button type="submit">Check possible schemes</button>
          </form>
          {error && <p className="error">{error}</p>}
        </section>

        <section>
          <div className="section-heading"><div><p className="eyebrow dark">Current catalog</p><h2>{visibleSchemes.length} schemes under review</h2></div><p>Every rule must be traced to an official source before the tool gives a definite preliminary result.</p></div>
          <div className="cards">
            {visibleSchemes.map((scheme) => <article className="card" key={scheme.id}>
              <div className="card-top"><span className={`pill ${scheme.category}`}>{scheme.category}</span><span className="status">{scheme.status.replace('_', ' ')}</span></div>
              <h3>{localize(scheme.name)}</h3><p>{localize(scheme.summary)}</p><p className="meta">{scheme.department}</p>
              {scheme.unresolved_conditions.length > 0 && <details><summary>Why it still needs review</summary><ul>{scheme.unresolved_conditions.map((item) => <li key={item.en}>{item.en}</li>)}</ul></details>}
              <a href={scheme.sources[0]?.url} target="_blank" rel="noreferrer">View official source</a>
            </article>)}
          </div>
        </section>
      </main>


      <section className="chat-section">
        <div className="shell chat-shell">
          <div className="section-heading"><div><p className="eyebrow dark">Scheme assistant</p><h2>{t.askTitle}</h2></div><p>Share only non-sensitive facts. Matches come from the same deterministic rules as Guided Screening.</p></div>
          <div className="chat-starters" aria-label="Suggested questions">
            {["What benefits does PMUY provide?", "Compare PMSBY and PMJJBY", "What documents does PM SVANidhi require?"].map((starter) => <button type="button" key={starter} onClick={() => setChatQuestion(starter)}>{starter}</button>)}
          </div>
          {Object.keys(chatProfile).length > 0 && <div className="chat-profile"><strong>What I understood</strong><div>{Object.entries(chatProfile).map(([field, value]) => <button type="button" key={field} onClick={() => setChatProfile((current) => { const next = { ...current }; delete next[field as keyof Profile]; return next })}>{field.replaceAll('_', ' ')}: {String(value)} ×</button>)}</div></div>}
          {chatResults.length > 0 && <div className="chat-results"><strong>Current screening</strong>{chatResults.slice(0, 4).map((result) => <div key={result.scheme_id}><span className={`decision ${result.decision}`}>{labels[result.decision]}</span> {result.scheme_name}{result.missing_fields.length > 0 && <small> · needs {result.missing_fields.join(', ').replaceAll('_', ' ')}</small>}</div>)}</div>}
          {chatFollowUps.length > 0 && <div className="chat-starters">{chatFollowUps.map((field) => <button type="button" key={field} onClick={() => setChatQuestion(`Tell me what you need to know about ${field.replaceAll('_', ' ')}`)}>Add {field.replaceAll('_', ' ')}</button>)}</div>}
          <div className="chat-log" aria-live="polite">
            {chatTurns.length === 0 && <p className="chat-empty">Ask about benefits, documents, application links, or differences between schemes.</p>}
            {chatTurns.map((turn, index) => <div className={`chat-turn ${turn.role}`} key={`${turn.role}-${index}`}>
              <strong>{turn.role === 'user' ? (language === 'hi' ? 'आप' : 'You') : (language === 'hi' ? 'योजना सहायक' : 'Scheme assistant')}</strong><p>{turn.content}</p>{turn.role === 'assistant' && <button type="button" onClick={() => speak(turn.content)}>{t.speak}</button>}
              {turn.citations && turn.citations.length > 0 && <ul className="chat-citations">{turn.citations.map((source) => <li key={source.source_id}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> <span>({source.authority}, reviewed {source.retrieved_at})</span></li>)}</ul>}
            </div>)}
            {chatLoading && <p className="chat-loading">Checking the reviewed catalog…</p>}
          </div>
          <form className="chat-form" onSubmit={askChat}>
            <label htmlFor="chat-question">Your scheme question</label>
            <div><input id="chat-question" value={chatQuestion} maxLength={1000} onChange={(event) => setChatQuestion(event.target.value)} placeholder={t.placeholder} /><button type="button" onClick={toggleRecording}>{recording ? t.stop : t.record}</button><button disabled={chatLoading || !chatQuestion.trim()} type="submit">{t.ask}</button></div>
          </form>
          {chatError && <p className="error">{chatError}</p>}
          {chatTurns.length > 0 && <button className="chat-reset" type="button" onClick={() => { setChatTurns([]); setChatProfile({}); setChatResults([]); setChatFollowUps([]); setChatError('') }}>{t.clear}</button>}
          <p className="chat-disclaimer">Do not share Aadhaar, account numbers, or other sensitive identifiers. The responsible authority makes every final eligibility decision.</p>
        </div>
      </section>

      {results.length > 0 && <section className="results"><div className="shell"><p className="eyebrow">Screening results</p><h2>What the current evidence can safely say</h2><div className="cards results-grid">
        {results.map((result) => <article className={`card result ${result.decision}`} key={result.scheme_id}>
          <span className="decision">{result.decision === 'potentially_eligible' ? 'Possible match under verified rules' : result.decision === 'likely_ineligible' ? 'Likely not a match under verified rules' : result.scheme_status === 'needs_review' && result.relevance === 'relevant_unverified' ? 'Relevant to your profile, rules awaiting verification' : 'More information needed'}</span><h3>{result.scheme_name}</h3>
          {result.missing_fields.length > 0 && <p><strong>Still needed:</strong> {result.missing_fields.join(', ')}</p>}
          {result.benefits.length > 0 && <p><strong>Possible benefit:</strong> {result.benefits.join('; ')}</p>}
          <p>{result.disclaimer}</p><a href={result.application_url} target="_blank" rel="noreferrer">Check official application information</a>
        </article>)}
      </div></div></section>}
    </>
  )
}

function BooleanField({ label, value, onChange }: { label: string; value?: boolean; onChange: (value: string) => void }) {
  return <label>{label}<select value={value === undefined ? '' : String(value)} onChange={(event) => onChange(event.target.value)}><option value="">Unknown / skip</option><option value="true">Yes</option><option value="false">No</option></select></label>
}

function NumberField({ label, value, onChange }: { label: string; value?: number; onChange: (value?: number) => void }) {
  return <label>{label}<input type="number" min="0" step="any" value={value ?? ''} onChange={(event) => onChange(event.target.value === '' ? undefined : Number(event.target.value))} /></label>
}
