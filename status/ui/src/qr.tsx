// Zero-dependency ISO/IEC 18004 QR Code encoder (Byte mode, ECC Level L, Versions 1-6) rendered as a single SVG path.

interface QrVersion {
  version: number
  size: number
  dataCodewords: number
  ecPerBlock: number
  blocks: number
  align: number[]
}

const VERSIONS: QrVersion[] = [
  { version: 1, size: 21, dataCodewords: 19, ecPerBlock: 7, blocks: 1, align: [] },
  { version: 2, size: 25, dataCodewords: 34, ecPerBlock: 10, blocks: 1, align: [6, 18] },
  { version: 3, size: 29, dataCodewords: 55, ecPerBlock: 15, blocks: 1, align: [6, 22] },
  { version: 4, size: 33, dataCodewords: 80, ecPerBlock: 20, blocks: 1, align: [6, 26] },
  { version: 5, size: 37, dataCodewords: 108, ecPerBlock: 26, blocks: 1, align: [6, 30] },
  { version: 6, size: 41, dataCodewords: 136, ecPerBlock: 18, blocks: 2, align: [6, 34] },
]

// Format bits for ECC Level L (01) + Mask 0 (000) with BCH(15,5) XOR 0x5412.
const FORMAT_BITS_L_MASK0 = 0x77c4

function gfMul(a: number, b: number): number {
  let res = 0
  let x = a
  let y = b
  for (let i = 0; i < 8; i++) {
    if (y & 1) res ^= x
    const carry = x & 0x80
    x = (x << 1) & 0xff
    if (carry) x ^= 0x1d
    y >>= 1
  }
  return res
}

function rsGenerator(degree: number): number[] {
  let poly = [1]
  let root = 1
  for (let i = 0; i < degree; i++) {
    const next = new Array<number>(poly.length + 1).fill(0)
    for (let j = 0; j < poly.length; j++) {
      next[j] ^= poly[j]
      next[j + 1] ^= gfMul(poly[j], root)
    }
    poly = next
    root = gfMul(root, 2)
  }
  return poly
}

function rsRemainder(data: number[], degree: number): number[] {
  const gen = rsGenerator(degree)
  const rem = new Array<number>(degree).fill(0)
  for (const byte of data) {
    const factor = byte ^ rem[0]
    rem.shift()
    rem.push(0)
    for (let i = 0; i < degree; i++) {
      rem[i] ^= gfMul(gen[i + 1], factor)
    }
  }
  return rem
}

function encodeCodewords(bytes: Uint8Array, spec: QrVersion): number[] {
  const bits: number[] = []
  const push = (val: number, len: number) => {
    for (let i = len - 1; i >= 0; i--) bits.push((val >> i) & 1)
  }
  push(0b0100, 4) // Byte mode
  push(bytes.length, 8)
  for (const byte of bytes) push(byte, 8)

  const maxBits = spec.dataCodewords * 8
  const term = Math.min(4, maxBits - bits.length)
  for (let i = 0; i < term; i++) bits.push(0)
  while (bits.length % 8 !== 0) bits.push(0)

  const data: number[] = []
  for (let i = 0; i < bits.length; i += 8) {
    let byte = 0
    for (let j = 0; j < 8; j++) byte = (byte << 1) | bits[i + j]
    data.push(byte)
  }
  const pads = [0xec, 0x11]
  for (let i = 0; data.length < spec.dataCodewords; i++) data.push(pads[i % 2])

  // Split into equal blocks (Versions 1-6 ECC-L all have even block splits) and interleave.
  const blockLen = spec.dataCodewords / spec.blocks
  const dataBlocks: number[][] = []
  const ecBlocks: number[][] = []
  for (let b = 0; b < spec.blocks; b++) {
    const slice = data.slice(b * blockLen, (b + 1) * blockLen)
    dataBlocks.push(slice)
    ecBlocks.push(rsRemainder(slice, spec.ecPerBlock))
  }

  const out: number[] = []
  for (let i = 0; i < blockLen; i++) {
    for (let b = 0; b < spec.blocks; b++) out.push(dataBlocks[b][i])
  }
  for (let i = 0; i < spec.ecPerBlock; i++) {
    for (let b = 0; b < spec.blocks; b++) out.push(ecBlocks[b][i])
  }
  return out
}

export function encodeQrMatrix(text: string): boolean[][] {
  const bytes = new TextEncoder().encode(text)
  const spec = VERSIONS.find((v) => bytes.length <= v.dataCodewords - 2) ?? VERSIONS[VERSIONS.length - 1]
  const payload = bytes.length <= spec.dataCodewords - 2 ? bytes : bytes.slice(0, spec.dataCodewords - 2)
  const size = spec.size

  const modules: boolean[][] = Array.from({ length: size }, () => Array<boolean>(size).fill(false))
  const fixed: boolean[][] = Array.from({ length: size }, () => Array<boolean>(size).fill(false))

  const setFixed = (r: number, c: number, dark: boolean) => {
    if (r < 0 || r >= size || c < 0 || c >= size) return
    modules[r][c] = dark
    fixed[r][c] = true
  }

  const placeFinder = (r0: number, c0: number) => {
    for (let r = -1; r <= 7; r++) {
      for (let c = -1; c <= 7; c++) {
        const inside = r >= 0 && r <= 6 && c >= 0 && c <= 6
        const border = r === 0 || r === 6 || c === 0 || c === 6
        const core = r >= 2 && r <= 4 && c >= 2 && c <= 4
        setFixed(r0 + r, c0 + c, inside && (border || core))
      }
    }
  }
  placeFinder(0, 0)
  placeFinder(0, size - 7)
  placeFinder(size - 7, 0)

  // Alignment patterns (skip corners overlapping finder patterns)
  for (const ar of spec.align) {
    for (const ac of spec.align) {
      if ((ar === 6 && ac === 6) || (ar === 6 && ac === size - 7) || (ar === size - 7 && ac === 6)) continue
      for (let r = -2; r <= 2; r++) {
        for (let c = -2; c <= 2; c++) {
          setFixed(ar + r, ac + c, Math.abs(r) === 2 || Math.abs(c) === 2 || (r === 0 && c === 0))
        }
      }
    }
  }

  // Timing patterns & fixed dark module
  for (let i = 8; i < size - 8; i++) {
    setFixed(6, i, i % 2 === 0)
    setFixed(i, 6, i % 2 === 0)
  }
  setFixed(size - 8, 8, true)

  // Reserve and write format information (ECC-L, Mask 0)
  const fmtBit = (idx: number) => ((FORMAT_BITS_L_MASK0 >> (14 - idx)) & 1) === 1
  const topLeftCoords: [number, number][] = [
    [8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8],
    [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8],
  ]
  const splitCoords: [number, number][] = [
    [size - 1, 8], [size - 2, 8], [size - 3, 8], [size - 4, 8], [size - 5, 8], [size - 6, 8], [size - 7, 8],
    [8, size - 8], [8, size - 7], [8, size - 6], [8, size - 5], [8, size - 4], [8, size - 3], [8, size - 2], [8, size - 1],
  ]
  for (let i = 0; i < 15; i++) {
    const bit = fmtBit(i)
    setFixed(topLeftCoords[i][0], topLeftCoords[i][1], bit)
    setFixed(splitCoords[i][0], splitCoords[i][1], bit)
  }

  // Place codewords in 2-column upward/downward zigzag, applying Mask 0 ((r + c) % 2 === 0)
  const codewords = encodeCodewords(payload, spec)
  let bitIdx = 0
  let upward = true
  for (let right = size - 1; right >= 1; right -= 2) {
    if (right === 6) right = 5
    for (let step = 0; step < size; step++) {
      const r = upward ? size - 1 - step : step
      for (const offset of [0, 1]) {
        const c = right - offset
        if (fixed[r][c]) continue
        let dark = false
        if (bitIdx < codewords.length * 8) {
          dark = ((codewords[bitIdx >> 3] >> (7 - (bitIdx & 7))) & 1) === 1
        }
        bitIdx += 1
        modules[r][c] = ((r + c) % 2 === 0) ? !dark : dark
      }
    }
    upward = !upward
  }
  return modules
}

export function QrCodeSvg({ value, className, label }: { value: string; className?: string; label?: string }) {
  const matrix = encodeQrMatrix(value)
  const size = matrix.length
  const parts: string[] = []
  for (let r = 0; r < size; r++) {
    for (let c = 0; c < size; c++) {
      if (matrix[r][c]) parts.push(`M${c},${r}h1v1h-1z`)
    }
  }
  return (
    <svg viewBox={`0 0 ${size} ${size}`} className={className} shapeRendering="crispEdges" role="img" aria-label={label ?? 'QR code'}>
      <path d={parts.join('')} fill="currentColor" />
    </svg>
  )
}
