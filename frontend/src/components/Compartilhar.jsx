import { useToast } from './ui'

// Ícones genéricos (traço) + cor de cada rede. Para usar os ícones oficiais das marcas,
// substitua os paths abaixo pelos SVGs dos kits de marca de cada rede.
const IC = {
  whatsapp: 'M21 11.5a8.4 8.4 0 0 1-12.3 7.4L3 21l2.1-5.6A8.4 8.4 0 1 1 21 11.5zM9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.6-2-1-1 .8a4 4 0 0 1-2.2-2.2l.8-1-1-2z',
  instagram: 'M4 8a2 2 0 0 1 2-2h2l1.5-2h5L16 6h2a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM12 17a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  telegram: 'M22 2 11 13M22 2l-7 20-4-9-9-4z',
  linkedin: 'M3 8h18v12H3zM8 8V5a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v3M3 13h18',
  facebook: 'M7 10v11H3V10zM7 20h9.5a2 2 0 0 0 2-1.6l1.4-7A2 2 0 0 0 18 9h-5V5a2 2 0 0 0-2-2l-4 7',
  link: 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7',
}

const Icone = ({ d }) => (
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={d} /></svg>
)

export default function Compartilhar({ vaga, compacto }) {
  const toast = useToast()
  const base = `${window.location.origin}/vagas/${vaga.id}`
  const url = base // texto/cópia
  const link = (rede) => encodeURIComponent(`${base}?o=${rede}`) // ?o= identifica de onde veio a visita
  const loja = vaga.confidencial || !vaga.loja_nome ? 'Shopping Carpina' : `${vaga.loja_nome} · Shopping Carpina`
  const texto = `Vaga: ${vaga.titulo} — ${loja}. Candidate-se pelo Banco de Talentos:`
  const t = encodeURIComponent(texto)

  const copiar = async (msg = 'Link da vaga copiado!') => {
    try { await navigator.clipboard.writeText(`${texto} ${base}?o=link`); toast(msg) }
    catch { window.prompt('Copie o link da vaga:', url) }
  }
  const instagram = async () => {
    // O Instagram não aceita compartilhamento por link na web: no celular abre o menu de compartilhar
    // (escolha Instagram > Stories/Direct); no computador o link é copiado para colar no post, bio ou direct.
    if (navigator.share) {
      try { await navigator.share({ title: vaga.titulo, text: texto, url: `${base}?o=instagram` }); return } catch { return }
    }
    try { await navigator.clipboard.writeText(`${texto} ${base}?o=instagram`); toast('Link copiado! Cole no Instagram (stories, bio ou direct).') } catch { window.prompt('Copie o link da vaga:', `${base}?o=instagram`) }
    window.open('https://www.instagram.com/', '_blank', 'noopener')
  }

  const redes = [
    { id: 'whatsapp', nome: 'WhatsApp', cor: '#25D366', href: `https://wa.me/?text=${t}%20${link('whatsapp')}` },
    { id: 'instagram', nome: 'Instagram', cor: '#C13584', onClick: instagram },
    { id: 'telegram', nome: 'Telegram', cor: '#229ED9', href: `https://t.me/share/url?url=${link('telegram')}&text=${t}` },
    { id: 'linkedin', nome: 'LinkedIn', cor: '#0A66C2', href: `https://www.linkedin.com/sharing/share-offsite/?url=${link('linkedin')}` },
    { id: 'facebook', nome: 'Facebook', cor: '#1877F2', href: `https://www.facebook.com/sharer/sharer.php?u=${link('facebook')}` },
  ]
  return (
    <div className={'compartilhar' + (compacto ? ' compacto' : '')}>
      <span className="rotulo">Compartilhar esta vaga</span>
      <div className="botoes-rede">
        {redes.map((r) => r.href
          ? <a key={r.id} className="rede" style={{ '--cor': r.cor }} href={r.href} target="_blank" rel="noopener noreferrer" aria-label={`Compartilhar no ${r.nome}`}><Icone d={IC[r.id]} /><span>{r.nome}</span></a>
          : <button key={r.id} type="button" className="rede" style={{ '--cor': r.cor }} onClick={r.onClick} aria-label={`Compartilhar no ${r.nome}`}><Icone d={IC[r.id]} /><span>{r.nome}</span></button>)}
        <button type="button" className="rede" style={{ '--cor': '#141F39' }} onClick={() => copiar()} aria-label="Copiar link"><Icone d={IC.link} /><span>Copiar link</span></button>
      </div>
    </div>
  )
}
