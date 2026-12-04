import { useId, type SVGProps } from 'react';

/** Pixelscroll mark rendered inline so the desktop UI does not depend on a separate asset request. */
export default function PixelscrollMark(props: SVGProps<SVGSVGElement>) {
  const rawId = useId().replace(/[^a-zA-Z0-9_-]/g, '');
  const tile = `ps-tile-${rawId}`;
  const shine = `ps-shine-${rawId}`;
  return (
    <svg viewBox="0 0 256 256" xmlns="http://www.w3.org/2000/svg" {...props}>
      <defs>
        <linearGradient id={tile} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#38376F" /><stop offset=".51" stopColor="#252647" /><stop offset="1" stopColor="#151A2C" />
        </linearGradient>
        <linearGradient id={shine} x1="0" y1="0" x2="1" y2="1">
          <stop stopColor="#B9AEFF" /><stop offset="1" stopColor="#7D7DDF" />
        </linearGradient>
      </defs>
      <rect x="9" y="9" width="238" height="238" rx="56" fill={`url(#${tile})`} />
      <rect x="11" y="11" width="234" height="234" rx="54" fill="none" stroke="#A89AF8" strokeOpacity=".3" strokeWidth="3" />
      <rect x="53" y="46" width="143" height="150" rx="20" fill="#706DB7" fillOpacity=".32" stroke="#9189DA" strokeWidth="8" />
      <rect x="62" y="57" width="143" height="150" rx="20" fill="#242843" stroke="#C2BCFF" strokeWidth="8" />
      <rect x="72" y="69" width="132" height="146" rx="19" fill="#191E35" stroke="#F4F1FF" strokeWidth="9" />
      <rect x="72" y="94" width="132" height="18" fill={`url(#${shine})`} />
      <path d="M118 132 C118 125 125 121 132 125 L166 146 C173 150 173 158 166 162 L132 183 C125 187 118 183 118 176 Z" fill="#E8E1FF" />
      <circle cx="91" cy="103" r="4" fill="#35335D" /><circle cx="104" cy="103" r="4" fill="#35335D" />
    </svg>
  );
}
