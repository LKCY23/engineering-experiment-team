import { describe, expect, it } from 'vitest'
import { firstLanguage, happened, LANGUAGES, since, span, waitingTitle, waitingWhere, WORDS } from './words'

/** Every word of one language, with functions called, as [where it stands, the word]. */
function spoken(words: unknown, path = ''): [string, string][] {
  if (typeof words === 'string') return [[path, words]]
  if (Array.isArray(words)) return words.flatMap((one, index) => spoken(one, `${path}.${index}`))
  if (typeof words === 'object' && words) return Object.entries(words).flatMap(([key, one]) => spoken(one, `${path}.${key}`))
  return []
}

describe('the words of the page', () => {
  it('are there in both languages, none of them empty', () => {
    const [en, zh] = LANGUAGES.map((language) => spoken(WORDS[language]))
    expect(zh.map(([path]) => path)).toEqual(en.map(([path]) => path))
    for (const [path, word] of [...en, ...zh]) expect(word.trim(), path).not.toBe('')
    expect(WORDS.zh.steps).toHaveLength(WORDS.en.steps.length)
    expect(WORDS.zh.columns).toHaveLength(WORDS.en.columns.length)
  })

  it('are Chinese in Chinese, but for the names that have no other form', () => {
    for (const [path, word] of spoken(WORDS.zh)) expect(word.replace(/GitHub|Claude/g, ''), path).not.toMatch(/[A-Za-z]{2,}/)
  })

  it('say what a session asks for, and who asks', () => {
    const asks = { what: 'permission', tool: 'Bash', worker: false } as const
    const item = { title: 'as the server said it', role: 'developer', asks }
    expect(waitingTitle(WORDS.en, item)).toBe('The developer asks for a permission: Bash')
    expect(waitingTitle(WORDS.zh, item)).toBe('开发者请求权限：Bash')
    expect(waitingTitle(WORDS.zh, { ...item, asks: { ...asks, worker: true } })).toBe('开发者为它的工作者请求权限：Bash')
    expect(waitingTitle(WORDS.zh, { title: 'Frozen configurations' })).toBe('Frozen configurations')
    expect(waitingWhere(WORDS.zh, { where: 'x', session: 'Developer · S1-T2' })).toBe('会话“Developer · S1-T2”')
    expect(waitingWhere(WORDS.zh, { where: 'Reserved path', pr: 12, occasion: null })).toBe('保留路径')
    expect(waitingWhere(WORDS.zh, { where: 'plan change', pr: 12, occasion: 'plan change' })).toBe('plan change')
  })

  it('say what happened, and keep the words of an event they do not know', () => {
    expect(happened(WORDS.zh, { code: 'permission', detail: 'Write', text: '' })).toBe('请求权限：Write')
    expect(happened(WORDS.en, { code: 'said', detail: 'Done.', text: '' })).toBe('said: Done.')
    expect(happened(WORDS.zh, { text: 'pushed to pull request 54' })).toBe('pushed to pull request 54')
    expect(happened(WORDS.zh, { code: 'new' as 'said', text: 'something new' })).toBe('something new')
  })

  it('say how long, and leave a name they do not know as it is', () => {
    expect([span(WORDS.en, 0), span(WORDS.en, 5), span(WORDS.en, 125), span(WORDS.en, 3000)]).toEqual(['now', '5m', '2h', '2d'])
    expect([since(WORDS.en, 0), since(WORDS.en, 5)]).toEqual(['just now', '5m ago'])
    expect([span(WORDS.zh, 0), span(WORDS.zh, 125), since(WORDS.zh, 5)]).toEqual(['刚刚', '2 小时', '5 分钟前'])
    expect([WORDS.zh.role('Developer'), WORDS.zh.role('guest'), WORDS.zh.taskState('In review'), WORDS.zh.kind('card')]).toEqual(['开发者', 'guest', '审查中', '方法卡片'])
    expect([WORDS.en.stageClosed(1), WORDS.en.nothingNeedsYouMore(1).slice(0, 14)]).toEqual(['Closed · 1 task merged', '1 role is work'])
  })

  it('begin in the language chosen here, or else in the browser\'s', () => {
    expect(firstLanguage('zh', 'en-GB')).toBe('zh')
    expect(firstLanguage('en', 'zh-CN')).toBe('en')
    expect(firstLanguage(null, 'zh-SG')).toBe('zh')
    expect(firstLanguage('fr', 'fr-FR')).toBe('en')
    expect(firstLanguage(undefined, undefined)).toBe('en')
  })
})
