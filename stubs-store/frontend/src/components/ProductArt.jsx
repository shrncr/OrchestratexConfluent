// Technical line drawings, one per category, in the style of a printed catalog plate.
// Ink on paper, hairline dimension marks, a "Fig." caption. No product photography.

const S = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.4, strokeLinecap: 'square', strokeLinejoin: 'miter' }
const THIN = { ...S, strokeWidth: 0.7 }

const ART = {
  'Rack Servers': (
    <>
      <g {...S}>
        {[30, 56, 82].map((y) => (
          <g key={y}>
            <rect x="34" y={y} width="132" height="20" />
            <path d={`M44 ${y + 6}v8M50 ${y + 6}v8M56 ${y + 6}v8M62 ${y + 6}v8`} />
            <path d={`M120 ${y + 10}h34`} />
            <rect x="74" y={y + 6} width="32" height="8" />
          </g>
        ))}
      </g>
      <g {...THIN}>
        <path d="M24 30v72M20 30h8M20 102h8" />
        <path d="M34 114h132M34 110v8M166 110v8" />
      </g>
    </>
  ),
  'Storage Arrays': (
    <>
      <g {...S}>
        <rect x="36" y="26" width="128" height="76" />
        {Array.from({ length: 8 }, (_, i) => (
          <g key={i}>
            <rect x={44 + i * 14.5} y="34" width="10" height="50" />
            <path d={`M${46 + i * 14.5} 78h6`} />
          </g>
        ))}
        <path d="M44 92h40" />
      </g>
      <g {...THIN}>
        <path d="M36 114h128M36 110v8M164 110v8M174 26v76M170 26h8M170 102h8" />
      </g>
    </>
  ),
  'Network Switches': (
    <>
      <g {...S}>
        <rect x="20" y="52" width="160" height="30" />
        {Array.from({ length: 12 }, (_, i) => (
          <g key={i}>
            <rect x={28 + i * 10} y="58" width="7" height="7" />
            <rect x={28 + i * 10} y="69" width="7" height="7" />
          </g>
        ))}
        <rect x="152" y="60" width="10" height="14" />
        <rect x="165" y="60" width="10" height="14" />
      </g>
      <g {...THIN}>
        <path d="M20 94h160M20 90v8M180 90v8" />
        <path d="M100 52V30M90 30h20" strokeDasharray="2 3" />
      </g>
    </>
  ),
  'Laptop Fleet Bundles': (
    <>
      <g {...S}>
        <path d="M56 24h88v56H56z" />
        <path d="M40 88h120l-8 10H48z" />
        <path d="M92 93h16" />
      </g>
      <g {...THIN} strokeDasharray="2 3">
        <path d="M64 18h88v56" />
        <path d="M72 12h88v56" />
      </g>
      <g {...THIN}>
        <path d="M40 112h120M40 108v8M160 108v8" />
      </g>
    </>
  ),
  'GPU Workstations': (
    <>
      <g {...S}>
        <rect x="66" y="14" width="68" height="96" />
        <rect x="76" y="24" width="48" height="12" />
        {[44, 54, 64, 74].map((y) => (
          <rect key={y} x="76" y={y} width="48" height="7" />
        ))}
        <circle cx="100" cy="96" r="6" />
      </g>
      <g {...THIN}>
        <path d="M144 14v96M140 14h8M140 110h8" />
      </g>
    </>
  ),
  'Support & Warranty': (
    <>
      <g {...S}>
        <rect x="52" y="20" width="96" height="88" />
        <path d="M52 40h96" />
        {[52, 64, 76, 88].map((y) => (
          <path key={y} d={`M62 ${y}h${y === 88 ? 40 : 76}`} />
        ))}
        <circle cx="128" cy="92" r="9" />
        <path d="M123 92l4 4 7-8" />
      </g>
      <g {...THIN}>
        <path d="M62 30h30" />
      </g>
    </>
  ),
}

export default function ProductArt({ category, fig, className = '' }) {
  return (
    <figure className={`text-ink ${className}`}>
      <svg viewBox="0 0 200 124" className="h-auto w-full" role="img" aria-label={`${category} drawing`}>
        {ART[category] ?? ART['Rack Servers']}
      </svg>
      {fig && (
        <figcaption className="mt-2 flex justify-between border-t border-ink/20 pt-1.5 font-mono text-sm text-ink-soft">
          <span>Fig. {fig}</span>
          <span>{category}</span>
        </figcaption>
      )}
    </figure>
  )
}
