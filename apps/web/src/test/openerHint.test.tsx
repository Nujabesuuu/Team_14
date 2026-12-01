import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'

import type { Match, Me, Message } from '@/api/types'
import { Chat } from '@/pages/Chat'
import { useAuth } from '@/stores/auth'
import { useChat } from '@/stores/chat'
import { useMatches } from '@/stores/matches'

const jsonResponse = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const HINT = 'You just played Overcooked 2 together. Rematch?'

const me: Me = {
  user: { id: 'u-olena', email: 'olena@test.dev', display_name: 'Olena', age: 21, is_premium: false, role: 'user' },
  profile: {
    bio: '',
    avatar_key: 'duelist',
    accent_color: '#E60012',
    photo_url: null,
    modes: ['dating'],
    role: 'support',
    playstyle: 'casual',
    comms: 'text',
    schedule: [],
    toxicity_tolerance: 2,
    timezone: 'Europe/Kyiv',
    games: [],
    onboarded: true,
  },
}

const match = (opener_hint: string | null): Match => ({
  id: 'm1',
  other: { id: 'u-max', display_name: 'Max', age: 23, avatar_key: 'sage', accent_color: '#1E90FF', photo_url: null, is_premium: false },
  source: 'post_game',
  conversation_id: 'c1',
  reveal: { my_stage: 1, their_stage: 1, my_consent: false, their_consent: false, early_request_from_me: false, early_request_from_them: false },
  compatibility: 64,
  last_message: null,
  created_at: '2026-12-01T18:00:00Z',
  opener_hint,
})

const sent = (body: string): Message => ({ id: 'msg1', conversation_id: 'c1', sender_id: 'u-olena', body, created_at: '2026-12-01T18:01:00Z' })

function renderChat() {
  return render(
    <MemoryRouter initialEntries={['/chat/c1']}>
      <Routes>
        <Route path="/chat/:conversationId" element={<Chat />} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.restoreAllMocks()
  useAuth.setState({ token: 't', me })
  useChat.setState({ threads: {} })
})

describe('first-message hint (US-15)', () => {
  it('shows the hint in an empty chat and sends exactly that text as the first message', async () => {
    useMatches.setState({ list: [match(HINT)], loaded: true })
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async (_input, init) =>
        init?.method === 'POST' ? jsonResponse(201, sent(HINT)) : jsonResponse(200, []),
      )
    renderChat()

    expect(await screen.findByTestId('opener-hint')).toHaveTextContent(HINT)
    fireEvent.click(screen.getByRole('button', { name: 'Send this' }))

    await waitFor(() => expect(screen.queryByTestId('opener-hint')).not.toBeInTheDocument())
    expect(screen.getByText(HINT)).toBeInTheDocument()
    const post = fetchMock.mock.calls.find(([, init]) => init?.method === 'POST')!
    expect(String(post[0])).toMatch(/\/conversations\/c1\/messages$/)
    expect(JSON.parse((post[1] as RequestInit).body as string)).toEqual({ body: HINT })
  })

  it('shows no hint once the conversation has messages', async () => {
    useMatches.setState({ list: [match(HINT)], loaded: true })
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(200, [sent('gg')]))
    renderChat()

    expect(await screen.findByText('gg')).toBeInTheDocument()
    expect(screen.queryByTestId('opener-hint')).not.toBeInTheDocument()
  })

  it('falls back to the old line when the server has no hint', async () => {
    useMatches.setState({ list: [match(null)], loaded: true })
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse(200, []))
    renderChat()

    expect(await screen.findByText(/The awkward part is over/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Send this' })).not.toBeInTheDocument()
  })
})
