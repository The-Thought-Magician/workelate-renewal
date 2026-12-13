import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { afterEach, describe, expect, it, vi } from 'vitest';
import Dashboard from '@/app/dashboard';
import { ThemeProvider } from '@/components/theme-provider';
import { chatBodies, server } from './server';

function page() {
  return render(
    <ThemeProvider>
      <Dashboard />
    </ThemeProvider>,
  );
}

async function ready() {
  await screen.findByRole('heading', { level: 2, name: /Has anyone secured the buses/ });
  await screen.findByRole('status', { name: 'Verdict' });
  await screen.findByRole('button', { name: /Clock stop 16:36/ });
  await vi.waitFor(() => expect(document.querySelectorAll('[data-record]').length).toBeGreaterThan(0));
  await vi.waitFor(() => expect(document.querySelector('[data-record="xa00000000007"]')).toHaveAttribute('data-standing', 'future'));
}

const stop = (time: string, who = 'Leena Das') => screen.getByRole('button', { name: new RegExp(`Clock stop ${time} IST, asked by ${who}`) });
const dot = (id: string) => document.querySelector(`[data-record="${id}"]`) as HTMLElement;

afterEach(() => {
  vi.useRealTimers();
  chatBodies.length = 0;
});

function reducedMotion() {
  const media = window.matchMedia;
  window.matchMedia = (query: string) => ({ ...media(query), matches: query.includes('reduce') }) as MediaQueryList;
  return () => {
    window.matchMedia = media;
  };
}

describe('timeline', () => {
  it('shows four lanes, the marked times, the stops and future records faded at 16:12', async () => {
    page();
    await ready();
    for (const lane of ['Supplier', 'Approvals', 'Follow-up', 'Reminders']) {
      expect(screen.getByRole('group', { name: `${lane} lane` })).toBeInTheDocument();
    }
    expect(screen.getByText('Promise due 15:30')).toBeInTheDocument();
    expect(screen.getByText('Cut-off 17:00')).toBeInTheDocument();
    expect(document.querySelector('[data-marker="promise"]')).not.toBeNull();
    expect(document.querySelector('[data-marker="cutoff"]')).not.toBeNull();

    expect(stop('16:12')).toHaveAttribute('aria-current', 'step');
    expect(screen.getByRole('button', { name: /Clock stop 16:12 IST, asked by Kavya Rao, no access/ })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Clock stop 16:24 IST/ })).toBeInTheDocument();

    expect(dot('xa00000000002')).toHaveAttribute('data-standing', 'visible');
    expect(dot('xa00000000007')).toHaveAttribute('data-standing', 'future');
    expect(dot('xa00000000010')).toHaveAttribute('data-standing', 'future');
    expect(dot('xa00000000007')).toHaveAccessibleName(/Handoff to Nisha Paul, accepted.*not yet visible/);
    const legend = within(screen.getByRole('list', { name: 'Legend' }));
    expect(legend.getByText('Not yet visible')).toBeInTheDocument();
    expect(legend.getByText('Hidden: no access')).toBeInTheDocument();
  });

  it('marks records hidden for access differently from future ones', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: /Clock stop 16:12 IST, asked by Kavya Rao/ }));
    await vi.waitFor(() => expect(dot('xa00000000002')).toHaveAttribute('data-standing', 'access'));
    expect(dot('xa00000000007')).toHaveAttribute('data-standing', 'access');
    expect(await screen.findByText('No access: nothing is shown')).toBeInTheDocument();
    expect(screen.getByRole('status', { name: 'Changes at this stop' })).toHaveTextContent('No access at 16:12');
  });

  it('shows the summary in a tooltip on hover and opens the record sheet on click', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.hover(dot('xa00000000004'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent('Vikram Shah: "This is getting expensive.');
    await user.unhover(dot('xa00000000004'));
    expect(screen.queryByRole('tooltip')).toBeNull();
    dot('xa00000000004').focus();
    expect(await screen.findByRole('tooltip')).toBeInTheDocument();
    await user.click(dot('xa00000000004'));
    expect(await screen.findByRole('dialog')).toHaveTextContent('xa00000000004');
  });

  it('moves between stops with the arrow keys', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('button', { name: /Clock stop 16:12 IST, asked by Kavya Rao/ })).toHaveAttribute('aria-current', 'step');
    await user.keyboard('{ArrowRight}');
    expect(stop('16:24')).toHaveAttribute('aria-current', 'step');
    await vi.waitFor(() => expect(dot('xa00000000007')).toHaveAttribute('data-standing', 'visible'));
    await user.keyboard('{ArrowLeft}');
    expect(screen.getByRole('button', { name: /Clock stop 16:12 IST, asked by Kavya Rao/ })).toHaveAttribute('aria-current', 'step');
  });

  it('says what changed at 16:24 and at 16:36', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(stop('16:24'));
    const strip = await screen.findByRole('status', { name: 'Changes at this stop' });
    expect(strip).toHaveTextContent('Changed at 16:24');
    const list = within(screen.getByRole('list', { name: 'Headline changes' }));
    const owner = list.getByText('Owner').closest('li') as HTMLElement;
    expect(owner).toHaveTextContent('Arjun Mehta');
    expect(owner).toHaveTextContent('Nisha Paul');
    await user.click(stop('16:36'));
    await vi.waitFor(() => expect(screen.getByRole('status', { name: 'Changes at this stop' })).toHaveTextContent('Changed at 16:36'));
    const bps = within(screen.getByRole('list', { name: 'Headline changes' })).getByText('Increase').closest('li') as HTMLElement;
    expect(bps).toHaveTextContent('1000 bps');
    expect(bps).toHaveTextContent('409 bps');
  });

  it('plays through the stops and stops at the last one', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Play' }));
    expect(screen.getByRole('button', { name: 'Pause' })).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(3600));
    expect(screen.getByRole('button', { name: /Clock stop 16:12 IST, asked by Kavya Rao/ })).toHaveAttribute('aria-current', 'step');
    await act(() => vi.advanceTimersByTimeAsync(3600));
    expect(stop('16:24')).toHaveAttribute('aria-current', 'step');
    await act(() => vi.advanceTimersByTimeAsync(3600));
    expect(stop('16:36')).toHaveAttribute('aria-current', 'step');
    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(8000));
    expect(stop('16:36')).toHaveAttribute('aria-current', 'step');
  });

  it('pauses when a stop is picked by hand', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Play' }));
    await user.click(stop('16:24'));
    expect(screen.getByRole('button', { name: 'Play' })).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(8000));
    expect(stop('16:24')).toHaveAttribute('aria-current', 'step');
  });

  it('steps without animation when the visitor prefers reduced motion', async () => {
    const restore = reducedMotion();
    try {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
      page();
      await ready();
      await user.click(screen.getByRole('button', { name: 'Play' }));
      await act(() => vi.advanceTimersByTimeAsync(3600));
      await act(() => vi.advanceTimersByTimeAsync(3600));
      expect(stop('16:24')).toHaveAttribute('aria-current', 'step');
      await vi.waitFor(() => expect(dot('xa00000000007')).toHaveAttribute('data-standing', 'visible'));
      expect(document.querySelector('.anim-pop, .anim-rise')).toBeNull();
    } finally {
      restore();
    }
  });

  it('animates what changed when motion is allowed', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(stop('16:24'));
    await vi.waitFor(() => expect(dot('xa00000000007')).toHaveAttribute('data-standing', 'visible'));
    expect(dot('xa00000000007')).toHaveClass('anim-pop');
    expect(dot('xa00000000002')).not.toHaveClass('anim-pop');
  });
});

describe('answer', () => {
  it('shows the verdict, five cards and the status chips', async () => {
    page();
    await ready();
    expect(screen.getByRole('status', { name: 'Verdict' })).toHaveTextContent(/Not reserved\.\s*Arjun Mehta.*must send the HOLD request.*before 17:00 IST/);
    for (const name of ['Reserved', 'Next step', 'Responsible', 'Approvals', 'Price']) {
      expect(screen.getByRole('region', { name })).toBeInTheDocument();
    }
    const chips = within(screen.getByRole('list', { name: 'Status' }));
    expect(chips.getByText('Reserved: no')).toBeInTheDocument();
    expect(chips.getByText('Follow-up: overdue')).toBeInTheDocument();
    expect(chips.getByText('Not cleared')).toBeInTheDocument();
    expect(chips.getByText('Over limit')).toBeInTheDocument();
  });

  it('draws the price waterfall with a label and value for every step', async () => {
    page();
    await ready();
    const steps = within(screen.getByRole('list', { name: 'Price steps' }));
    const li = steps.getAllByRole('listitem').map((x) => x.textContent);
    expect(li).toEqual([
      '48,00,000Original',
      '+4,80,000Riders',
      '52,80,000Current',
      '+5,28,000Increase10%',
      '58,08,000Offer',
      '+1,20,000Mobilisation, once',
      '59,28,000Year one',
    ]);
  });

  it('puts each claim on the axis with its gap and reason, and tells the sender kinds apart', async () => {
    page();
    await ready();
    const claims = within(screen.getByRole('list', { name: 'Claims' }));
    const eight = claims.getByText('8%').closest('li') as HTMLElement;
    expect(eight).toHaveTextContent('2 points below the real 10%');
    expect(eight).toHaveTextContent('Reason: leaves out the mandatory Dispatch line.');
    expect(within(eight).getByText('Supplier')).toBeInTheDocument();
    expect(within(eight).getAllByRole('button')).toHaveLength(3);
    const other = claims.getByText('4.5%').closest('li') as HTMLElement;
    expect(within(other).getByText('Other sender')).toBeInTheDocument();
    expect(within(other).getByRole('img', { name: '4.5% other sender' })).toBeInTheDocument();
  });

  it('words the approvals with limits, signers and decisions', async () => {
    page();
    await ready();
    const card = within(screen.getByRole('region', { name: 'Approvals' }));
    expect(card.getByText(/: increase limit 6%, year-one limit INR 58,00,000\./)).toBeInTheDocument();
    expect(card.getByText(/\(revision 2\) is over a limit\./)).toBeInTheDocument();
    expect(card.getByText('Vikram Shah')).toBeInTheDocument();
    expect(card.getByText(/said "hold" on sign-off/)).toBeInTheDocument();
    expect(card.getByText('Neha Iyer')).toBeInTheDocument();
    expect(card.getByText(/said "cleared" on sign-off/)).toBeInTheDocument();
  });

  it('keeps evidence, rejected records and drafts collapsed until opened', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    for (const name of [/^Evidence/, /^Rejected records/, /^Drafts/]) {
      expect(screen.getByRole('button', { name })).toHaveAttribute('aria-expanded', 'false');
    }
    expect(screen.queryByText('Simulation, never sent')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Rejected records/ }));
    expect(screen.getByText('Document: other parent')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Drafts/ }));
    expect(screen.getByText(/SIMULATION ONLY - this draft is never sent\./)).toBeInTheDocument();
  });
});

describe('task picker', () => {
  it('opens on the opening task with its lot, city, owner, due time and outcome', async () => {
    page();
    await ready();
    const strip = within(screen.getByRole('group', { name: 'Chosen task' }));
    expect(strip.getByText('PN-N12 · Pune')).toBeInTheDocument();
    expect(strip.getByText('Arjun Mehta')).toBeInTheDocument();
    expect(strip.getByText('due 15:30')).toBeInTheDocument();
    expect(strip.getByText('closed late')).toBeInTheDocument();
    expect(strip.getByText('x79d7179279ab')).toBeInTheDocument();
  });

  it('opens the palette with Ctrl+K, filters as you type and switches the task', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.keyboard('{Control>}k{/Control}');
    const input = await screen.findByRole('combobox', { name: 'Search tasks' });
    expect(screen.getByRole('status')).toHaveTextContent('2 tasks');
    await user.type(input, 'noida');
    expect(screen.getByRole('status')).toHaveTextContent('1 of 2 tasks match');
    const options = screen.getAllByRole('option');
    expect(options).toHaveLength(1);
    expect(options[0]).toHaveTextContent('NO-L07 · Noida');
    expect(options[0]).toHaveTextContent('Nisha Paul');
    expect(options[0]).toHaveTextContent('expired');
    await user.click(options[0]);
    await screen.findByRole('heading', { level: 2, name: 'Other task question' });
    expect(within(screen.getByRole('group', { name: 'Chosen task' })).getByText('NO-L07 · Noida')).toBeInTheDocument();
  });

  it('searches 240 rollout tasks and shows the first 50 with the count', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Rollout' }));
    await screen.findByRole('heading', { level: 2, name: 'Rollout question' });
    await user.click(screen.getByRole('button', { name: 'Search tasks' }));
    expect(await screen.findByRole('status')).toHaveTextContent('240 tasks, showing the first 50');
    expect(screen.getAllByRole('option')).toHaveLength(50);
    await user.type(screen.getByRole('combobox', { name: 'Search tasks' }), 'kochi');
    expect(screen.getByRole('status')).toHaveTextContent('48 of 240 tasks match');
    expect(screen.getAllByRole('option')).toHaveLength(48);
    await user.clear(screen.getByRole('combobox', { name: 'Search tasks' }));
    await user.type(screen.getByRole('combobox', { name: 'Search tasks' }), 'lot-17 indore nisha');
    expect(screen.getAllByRole('option')).toHaveLength(2);
  });
});

describe('record sheet', () => {
  it('opens from a record ID and shows its fields', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    const card = screen.getByRole('region', { name: 'Price' });
    await user.click(within(card).getAllByRole('button', { name: 'Open record x644f190f879f' })[0]);
    const sheet = await screen.findByRole('dialog');
    expect(await within(sheet).findByText('Night shift renewal')).toBeInTheDocument();
    expect(within(sheet).getByText('kavya.rao@copperleaf.example')).toBeInTheDocument();
    expect(within(sheet).getByText('Table: mail')).toBeInTheDocument();
  });

  it('says so when a record is not visible', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(dot('xa00000000007'));
    expect(await screen.findByText(/not visible to this viewer/)).toBeInTheDocument();
  });
});

describe('chat panel', () => {
  it('slides in from the Ask button and closes again', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    expect(screen.queryByRole('complementary', { name: 'Chat' })).toBeNull();
    const ask = screen.getByRole('button', { name: 'Ask' });
    await user.click(ask);
    expect(ask).toHaveAttribute('aria-expanded', 'true');
    const panel = screen.getByRole('complementary', { name: 'Chat' });
    expect(within(panel).getByRole('button', { name: 'Are the buses booked?' })).toBeInTheDocument();
    await user.click(within(panel).getByRole('button', { name: 'Close chat' }));
    expect(screen.queryByRole('complementary', { name: 'Chat' })).toBeNull();
  });

  it('shows a model reply with its badge, then a blocked reply with guard reasons', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Ask' }));
    await user.click(screen.getByRole('button', { name: 'Are the buses booked?' }));
    expect(await screen.findByText(/The buses are not booked yet\./)).toBeInTheDocument();
    expect(screen.getByText('model')).toBeInTheDocument();
    expect(chatBodies[0]).toMatchObject({ size: '1000', question: 'x29e267e6f08b', message: 'Are the buses booked?', session: {} });

    await user.type(screen.getByRole('textbox', { name: 'Your message' }), 'Is the supplier figure the full increase?');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByText(/Facts only: no valid HOLD request/)).toBeInTheDocument();
    expect(screen.getByText('facts only')).toBeInTheDocument();
    expect(screen.getByText('figure not in the facts')).toBeInTheDocument();
    expect(chatBodies[1]).toMatchObject({ session: { questions: ['Are the buses booked?'] } });
    const blocked = screen.getByRole('button', { name: /Blocked model reply \(unchecked\)/ });
    expect(screen.queryByText(/The increase is 12%/)).toBeNull();
    await user.click(blocked);
    expect(screen.getByText(/The increase is 12% and the buses are secured\./)).toBeInTheDocument();
  });

  it('keeps the thread when the panel is closed and opened again', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Ask' }));
    await user.click(screen.getByRole('button', { name: 'Are the buses booked?' }));
    await screen.findByText(/The buses are not booked yet\./);
    await user.click(screen.getByRole('button', { name: 'Close chat' }));
    await user.click(screen.getByRole('button', { name: 'Ask' }));
    expect(screen.getByText(/The buses are not booked yet\./)).toBeInTheDocument();
  });

  it('shows an error from the API in the thread', async () => {
    server.use(http.post('http://localhost:3000/api/chat', () => HttpResponse.json({ error: 'unauthorized' }, { status: 401 })));
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: 'Ask' }));
    await user.click(screen.getByRole('button', { name: 'Are the buses booked?' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('unauthorized');
  });
});

describe('theme toggle', () => {
  it('cycles system, light and dark and sets the class on the page', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    const toggle = screen.getByRole('button', { name: /^Theme: system/ });
    await user.click(toggle);
    expect(await screen.findByRole('button', { name: /^Theme: light/ })).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /^Theme: light/ }));
    expect(await screen.findByRole('button', { name: /^Theme: dark/ })).toBeInTheDocument();
    expect(document.documentElement).toHaveClass('dark');
  });
});
