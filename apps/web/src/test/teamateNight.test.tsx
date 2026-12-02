import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

import type { Event } from '@/api/types'
import { EventCard } from '@/features/events/EventCard'

const event = (is_official: boolean): Event => ({
  id: 'e1',
  host: { id: 'u-mod', display_name: 'Iryna', age: 28, avatar_key: 'strategist', accent_color: '#F4F1EA', photo_url: null, is_premium: false },
  game: { id: 'g1', name: 'Overcooked 2', slug: 'overcooked-2', is_chill: true, cover_color: '#F7A823' },
  kind: 'squad',
  title: is_official ? 'Teamate Night · Overcooked 2' : 'Overcooked for two',
  starts_at: '2026-12-04T18:00:00Z',
  max_slots: 8,
  status: 'open',
  is_official,
  participants: [],
  is_host: false,
  is_participant: false,
  created_at: '2026-12-01T10:00:00Z',
  started_at: null,
  finished_at: null,
  counted_at: null,
  confirmations: 0,
  confirmed_by_me: false,
  feedback_closes_at: null,
})

describe('Teamate Night in the feed (US-05)', () => {
  it('marks an official event', () => {
    render(<MemoryRouter><EventCard event={event(true)} /></MemoryRouter>)
    expect(screen.getByText('Teamate Night')).toBeInTheDocument()
  })

  it('does not mark an ordinary event', () => {
    render(<MemoryRouter><EventCard event={event(false)} /></MemoryRouter>)
    expect(screen.queryByText('Teamate Night')).not.toBeInTheDocument()
  })
})
