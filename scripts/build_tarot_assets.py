"""Build our original, dependency-free vector artwork. Not run by the application."""
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "backend/app/entertainment/resources/tarot"
root.mkdir(parents=True, exist_ok=True)
roman = ["0", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI",
         "XII", "XIII", "XIV", "XV", "XVI", "XVII", "XVIII", "XIX", "XX", "XXI"]
art = [
    '<path d="M35 198l35-60 25 34 20-26 30 52M90 138l10-26 20 2M100 112l-8-25"/><circle cx="101" cy="73" r="10"/><circle cx="46" cy="79" r="15"/><path d="M95 158l-13 40m19-40 12 40"/>',
    '<path d="M47 184h86M58 184v28m64-28v28M91 98v62M81 110l10-12 17 12M78 122l-22 25m47-25 20 25"/><circle cx="91" cy="82" r="12"/><path d="M50 62c0-15 20-15 40 0s40 15 40 0-20-15-40 0-40 15-40 0z"/><path d="M72 166h36m-18-9v18"/>',
    '<path d="M41 83v121m14-121v121m70-121v121m14-121v121M36 83h24m60 0h24"/><path d="M95 74a27 27 0 1 0 23 42A28 28 0 0 1 95 74z"/><path d="M62 197l28-68 28 68z"/><circle cx="90" cy="158" r="7"/>',
    '<path d="M90 195v-67m0 45c-37 2-38-26-38-26s34-5 38 26m0 6c35 1 39-27 39-27s-34-3-39 27"/><circle cx="90" cy="101" r="15"/><circle cx="90" cy="76" r="13"/><circle cx="65" cy="101" r="13"/><circle cx="115" cy="101" r="13"/><circle cx="90" cy="126" r="13"/><path d="M56 205h68"/>',
    '<path d="M45 206V112h90v94M40 112V89h15v12h15V89h15v12h15V89h15v12h15V89h15v23M73 206v-38a17 17 0 0 1 34 0v38M58 125v18m64-18v18"/><path d="M73 64l7-16 10 10 10-10 7 16z"/>',
    '<path d="M63 191l54-89m-10 89-54-89M64 164l12 8m-4-20 12 8m23 4-12 8m4-20-12 8"/><circle cx="61" cy="91" r="15"/><circle cx="119" cy="91" r="15"/><path d="M90 47v25m-10-14h20M53 209h74"/>',
    '<path d="M90 98c-38-41-66 5 0 51 66-46 38-92 0-51z"/><path d="M58 209v-31m64 31v-31m-64 8 32-16 32 16M90 170v-21"/><circle cx="58" cy="164" r="11"/><circle cx="122" cy="164" r="11"/><path d="M90 53v15m-29-8 8 12m50-12-8 12"/>',
    '<path d="M46 154h88l-9 35H55zM60 154l8-31h44l8 31M69 123V96h42v27M90 96V58m-10 10 10-10 10 10"/><circle cx="64" cy="199" r="12"/><circle cx="116" cy="199" r="12"/><path d="M64 191v16m-8-8h16m44-8v16m-8-8h16"/>',
    '<circle cx="90" cy="143" r="47"/><path d="M60 119l-7-18 24 6m26 0 24-6-7 18M65 146l13-5m24 0 13 5M80 162l10 7 10-7m-10 7v12m-15 0q15 13 30 0"/><path d="M65 66c0-13 13-13 25 0s25 13 25 0-13-13-25 0-25 13-25 0z"/>',
    '<path d="M64 200l17-82 23 29 17 53zM115 87v124m-26-97 30-10M53 211h77"/><circle cx="84" cy="100" r="11"/><path d="M119 70h25v37h-25zM131 70V57m-8 31 8-11 8 11-8 11z"/><path d="M39 94l8-16 8 16-8 16z"/>',
    '<circle cx="90" cy="139" r="53"/><circle cx="90" cy="139" r="35"/><circle cx="90" cy="139" r="8"/><path d="M90 86v45m0 16v45m-53-53h45m16 0h45M53 102l31 31m12 12 31 31m0-74-31 31m-12 12-31 31M79 63l11-15 11 15"/>',
    '<path d="M90 66v140m-33 0h66M46 98h88M57 98l-22 49h44zM123 98l-22 49h44zM76 61h28"/><path d="M35 147q22 22 44 0m22 0q22 22 44 0"/><circle cx="90" cy="85" r="7"/>',
    '<path d="M40 67h100M90 67v45l-20 25 24 20m-4-45 28 20M79 145l12 32m0 0v18"/><circle cx="91" cy="208" r="12"/><circle cx="91" cy="208" r="23" stroke-dasharray="2 7"/><path d="M43 67v-13m94 13V54"/>',
    '<path d="M90 213V77m0 29L62 85m28 43 31-26m-31 47-38-20m38 42 33-20M48 213h84"/><path d="M72 65c-17-7-17-21 0-25 17 4 17 18 0 25zM126 184c-17-7-17-21 0-25 17 4 17 18 0 25z"/><circle cx="43" cy="177" r="8"/>',
    '<path d="M39 91h43l-6 31H45zM98 162h43l-6 31h-31zM48 91l-4-22m30 22 4-22M107 162l-4-22m30 22 4-22M67 126c0 29 47-1 47 31"/><path d="M80 65l10-17 10 17M46 216h89M43 197l9-5 8 5"/>',
    '<path d="M62 93l-9-29 25 16m24 0 25-16-9 29M90 88l30 35-30 35-30-35zM76 119l-8 3m36-3 8 3M80 143h20M62 180c-28-18-37 21-9 23 14 0 14-18 0-18m65-5c28-18 37 21 9 23-14 0-14-18 0-18M62 180l17-19m39 19-17-19"/>',
    '<path d="M63 211l6-99h46l6 99M64 112V94h17v12h18V94h17v18M78 138h25m-27 25h30m-32 25h35M49 211h85M94 49l-16 35h20l-15 30"/><path d="M43 115l-10 21m105-33 10 21m-10 49 11 13"/>',
    '<path d="M90 64l10 26 28 2-21 18 7 28-24-15-24 15 7-28-21-18 28-2zM45 187q45-28 90 0m-90 18q45-28 90 0M41 66v13m-6-6h12m87 65v13m-6-6h12"/>',
    '<path d="M102 66a41 41 0 1 0 29 62A43 43 0 0 1 102 66zM39 207q51-33 102 0M44 222q46-26 92 0"/><path d="M90 169v21m-25-16 4 18m45-18-4 18M48 73l5-10 5 10-5 10z"/>',
    '<circle cx="90" cy="126" r="34"/><path d="M90 69V53m0 146v-16M33 126H19m142 0h-14M50 86 39 75m102 102-11-11M50 166l-11 11M130 86l11-11M76 124h3m22 0h3M77 139q13 14 26 0M43 219q47-21 94 0"/>',
    '<path d="M61 90h58l-12 27H73zM90 117v24m-17 0h34M48 212l22-55m40 0 22 55M90 157v55M40 212h100M72 66l-9-14m27 10V43m18 23 9-14"/><path d="M69 184q21-14 42 0"/>',
    '<ellipse cx="90" cy="136" rx="44" ry="69"/><ellipse cx="90" cy="136" rx="35" ry="59"/><path d="M67 79l-13 2m8 15-15 4m12 16-15 4m15 19-15 4m18 18-15 4m20 18-13 2M113 79l13 2m-8 15 15 4m-12 16 15 4m-15 19 15 4m-18 18 15 4m-20 18 13 2"/><path d="M90 100l20 36-20 36-20-36z"/>',
]
for index, drawing in enumerate(art):
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 280">
<rect width="180" height="280" rx="10" fill="#fffcf6"/>
<g fill="none" stroke="#b14d22" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
<rect x="8" y="8" width="164" height="264" rx="7"/><rect x="15" y="15" width="150" height="250" rx="4"/>
{drawing}
<path d="M43 244h32m30 0h32M90 237l7 7-7 7-7-7z"/>
</g><text x="90" y="37" text-anchor="middle" font-family="Georgia,serif" font-size="14" fill="#b14d22">{roman[index]}</text>
</svg>'''
    (root / f"{index:02d}.svg").write_text(svg, encoding="utf-8")
print(f"Created {len(art)} original SVG illustrations in {root}")
