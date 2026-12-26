import "./orbit.css";

export function Orbit() {
  return (
    <svg className="orbit-scene" viewBox="-420 -340 840 680" aria-hidden="true">
      <defs>
        <radialGradient id="planet" cx=".32" cy=".16" r=".82">
          <stop stopColor="#f5f7ff" />
          <stop offset=".16" stopColor="#acb9ff" />
          <stop offset=".43" stopColor="#536aff" />
          <stop offset=".73" stopColor="#202e86" />
          <stop offset="1" stopColor="#0a1025" />
        </radialGradient>
        <radialGradient id="halo">
          <stop stopColor="#728aff" stopOpacity=".68" />
          <stop offset="1" stopColor="#384dd9" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle r="270" fill="url(#halo)" />
      <g transform="rotate(-35)">
        {[0,1,2,3,4,5,6].map(i => (
          <ellipse key={i} rx={145+i*49} ry={56+i*25} fill="none"
            stroke="#acb9ff" strokeOpacity={i===3?.75:.24} strokeWidth={i===3?1.8:1}/>
        ))}
        <circle r="108" fill="url(#planet)" />
        <path d="M-292 0a292 131 0 0 0 584 0" fill="none" stroke="#d9dfff" strokeWidth="2" />
        <g className="satellite"><circle r="22" fill="url(#halo)"/><circle r="6" fill="white"/></g>
        <circle cx="-292" r="10" fill="#acb9ff"/>
        <circle cx="292" r="6" fill="#acb9ff"/>
      </g>
    </svg>
  );
}
