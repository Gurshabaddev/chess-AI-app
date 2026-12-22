// Original vector pieces, drawn on a 48 unit grid.
const ink = "#192321";
const paper = "#fffefa";
export function Piece({ p }: { p: string }) {
  const type = p.toLowerCase();
  const light = p !== type;
  const detail = light ? ink : paper;
  const base = (
    <>
      <path d="M12 36 Q9 37 8 42 H40 Q39 37 36 36 Z" />
      <path stroke={detail} strokeWidth="1.5" d="M13 36H35" />
    </>
  );
  return (
    <svg
      className="piece"
      aria-hidden="true"
      viewBox="0 0 48 48"
      fill={light ? paper : ink}
      stroke={ink}
      strokeLinejoin="round"
      strokeLinecap="round"
      strokeWidth="2.2"
    >
      {type === "p" ? (
        <>
          <path d="M11 41 Q11 35 16 32 Q20 28 19 23 Q14 21 16 17 L18 16 Q16 7 24 7 Q32 7 30 16 L32 17 Q34 21 29 23 Q28 28 32 32 Q37 35 37 41 Z" />
          <path d="M19 23H29" stroke={detail} strokeWidth="1.4" />
        </>
      ) : type === "n" ? (
        <>
          <path d="M12 36 Q13 30 22 23 L23 19 L19 22 L12 26 Q10 29 7 26 L5.5 23 L11 14 L16 10 L15 4 L22 8 L26 4 L27 9 Q39 16 36 36 Z" />
          <path
            d="M27 12 Q36 21 32 32 M11 23L9 24"
            stroke={detail}
            strokeWidth="1.6"
            fill="none"
          />
          <circle cx="16" cy="15.5" r="1.55" stroke="none" fill={detail} />
          {base}
        </>
      ) : type === "r" ? (
        <>
          <path d="M11 36 L15 31 V18 L10 14 V6 H16 V11 H21 V6 H27 V11 H32 V6 H38 V14 L33 18 V31 L37 36 Z" />
          <path stroke={detail} strokeWidth="1.5" d="M15 18H33 M15 31H33" />
          {base}
        </>
      ) : type === "b" ? (
        <>
          <circle cx="24" cy="6" r="3" />
          <path d="M12 36 Q19 33 18 28 Q7 20 24 8 Q41 20 30 28 Q29 33 36 36Z" />
          <path
            fill="none"
            stroke={detail}
            strokeWidth="1.7"
            d="M18 28 H30 M18 31H30 M20 15 L25 21"
          />
          {base}
        </>
      ) : type === "q" ? (
        <>
          <path d="M12 36 L5 14 L15 24 L14 10 L21 22 L24 6 L27 22 L34 10 L33 24 L43 14 L36 36 Z" />
          {[
            [5, 14],
            [14, 10],
            [24, 6],
            [34, 10],
            [43, 14],
          ].map(([cx, cy]) => (
            <circle key={cx} cx={cx} cy={cy} r="2.6" />
          ))}
          <path
            d="M12 30Q24 26 36 30 M13 33Q24 29 35 33"
            fill="none"
            stroke={detail}
            strokeWidth="1.5"
          />
          {base}
        </>
      ) : (
        <>
          <path d="M24 3V13M19.5 7H28.5" strokeWidth="2.8" />
          <path d="M24 19 Q25 10 36 14 Q46 19 36 29 L35 36 H13 L12 29 Q2 19 12 14 Q23 10 24 19Z" />
          <path
            d="M24 26 Q14 15 24 10 Q34 15 24 26"
            stroke={detail}
            strokeWidth="1.6"
          />
          <path
            d="M13 29Q24 25 35 29 M13 33Q24 29 35 33"
            fill="none"
            stroke={detail}
            strokeWidth="1.6"
          />
          {base}
        </>
      )}
    </svg>
  );
}
