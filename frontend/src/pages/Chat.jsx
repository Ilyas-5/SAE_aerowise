import { useEffect, useRef, useState } from 'react'

const resume = (input) => {
  const t = Object.values(input).join(', ')
  return t.length > 72 ? t.slice(0, 72) + '…' : t
}

const SUGGESTIONS = [
  'Top 10 des espèces les plus dangereuses autour de LFPG',
  "Quelles espèces protégées à moins de 5 km d'Orly ?",
  'Répartition des observations par mois autour de LFPO',
  'Parle-moi du vanneau huppé',
]

export default function Chat() {
  const [messages, setMessages] = useState([])
  const [saisie, setSaisie] = useState('')
  const [attente, setAttente] = useState(false)
  const bas = useRef(null)

  useEffect(() => { bas.current?.scrollIntoView({ behavior: 'smooth' }) }, [messages])

  const majDernier = (fn) =>
    setMessages((prev) => {
      const suivant = [...prev]
      suivant[suivant.length - 1] = fn(suivant[suivant.length - 1])
      return suivant
    })

  const envoyer = async (texteForce) => {
    const texte = (texteForce ?? saisie).trim()
    if (!texte || attente) return
    const historique = [...messages, { role: 'user', content: texte }]
    setMessages([...historique, { role: 'assistant', content: '', steps: [], enCours: true }])
    setSaisie('')
    setAttente(true)
    try {
      const res = await fetch('/api/agent/chat/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: historique.map(({ role, content }) => ({ role, content })),
        }),
      })
      if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)

      const lecteur = res.body.getReader()
      const dec = new TextDecoder()
      let tampon = ''
      for (;;) {
        const { done, value } = await lecteur.read()
        if (done) break
        tampon += dec.decode(value, { stream: true })
        let coupe
        while ((coupe = tampon.indexOf('\n\n')) >= 0) {
          const ligne = tampon.slice(0, coupe).trim()
          tampon = tampon.slice(coupe + 2)
          if (!ligne.startsWith('data:')) continue
          const evt = JSON.parse(ligne.slice(5))
          if (evt.type === 'delta') majDernier((m) => ({ ...m, content: m.content + evt.text }))
          else if (evt.type === 'etape') majDernier((m) => ({ ...m, steps: [...m.steps, { tool: evt.tool, input: evt.input }] }))
          else if (evt.type === 'fin') majDernier((m) => ({ ...m, enCours: false }))
        }
      }
      majDernier((m) => ({ ...m, enCours: false }))
    } catch (e) {
      majDernier((m) => ({ ...m, content: m.content || `Erreur : ${e.message || e}`, enCours: false }))
    } finally {
      setAttente(false)
    }
  }

  return (
    <div className="chat">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' }}>
        <div>
          <div className="eyebrow">Agent à outils · SQL réel + recherche sémantique</div>
          <h1 style={{ marginBottom: 18 }}>Assistant</h1>
        </div>
        {messages.length > 0 && (
          <button className="fermer" onClick={() => setMessages([])} disabled={attente}>
            Nouvelle conversation
          </button>
        )}
      </div>
      <div className="messages">
        {messages.length === 0 && (
          <div className="suggestions">
            <div className="vide" style={{ paddingBottom: 12 }}>Pose une question sur les espèces ou un aéroport — ou pars d'un exemple :</div>
            {SUGGESTIONS.map((sug) => (
              <button key={sug} className="suggestion" onClick={() => envoyer(sug)}>{sug}</button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <span className={m.enCours ? 'curseur' : ''}>{m.content}</span>
            {m.enCours && !m.content && !m.steps?.length && <span className="attente">l'agent réfléchit…</span>}
            {m.steps?.length > 0 && (
              <div className="etapes">
                {m.steps.map((s, j) => (
                  <span key={j} className="etape" title={JSON.stringify(s.input)}>→ {s.tool}({resume(s.input)})</span>
                ))}
              </div>
            )}
          </div>
        ))}
        <div ref={bas} />
      </div>
      <div className="saisie">
        <input className="champ" placeholder="Poser une question sur les espèces ou un aéroport…"
               value={saisie} onChange={(e) => setSaisie(e.target.value)}
               onKeyDown={(e) => e.key === 'Enter' && envoyer()} aria-label="Message" />
        <button className="envoyer" onClick={() => envoyer()} disabled={attente || !saisie.trim()}>Envoyer</button>
      </div>
    </div>
  )
}
