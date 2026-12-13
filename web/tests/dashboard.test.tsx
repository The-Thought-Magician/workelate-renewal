import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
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
}

describe('task rail', () => {
  it('lists tasks by title with org and owner, and a stop list that follows the task', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    const stops = screen.getByRole('list', { name: /Clock stops of this task/ });
    expect(within(stops).getAllByRole('button')).toHaveLength(3);

    const tasks = screen.getByRole('list', { name: 'Tasks' });
    expect(within(tasks).getAllByText('Confirm bus reservation with Kavya')).toHaveLength(2);
    expect(within(tasks).getByText(/TW · Nisha Paul · due 14 Dec 15:38 IST · 1 question$/)).toBeInTheDocument();

    await user.click(within(tasks).getByText(/Nisha Paul/));
    await screen.findByRole('heading', { level: 2, name: 'Other task question' });
    expect(within(screen.getByRole('list', { name: /Clock stops of this task/ })).getAllByRole('button')).toHaveLength(1);
  });

  it('filters the task list by owner name as you type', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.type(screen.getByRole('searchbox', { name: 'Search tasks' }), 'nisha');
    const tasks = screen.getByRole('list', { name: 'Tasks' });
    expect(within(tasks).getAllByRole('button')).toHaveLength(1);
    expect(screen.getByText('1 task')).toBeInTheDocument();
  });

  it('moves between stops with the arrow keys', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    const stops = within(screen.getByRole('list', { name: /Clock stops of this task/ })).getAllByRole('button');
    stops[0].focus();
    await user.keyboard('{ArrowDown}');
    expect(stops[1]).toHaveFocus();
    expect(stops[1]).toHaveAttribute('aria-current', 'step');
  });
});

describe('one stop', () => {
  it('shows the verdict, five cards, status chips and the 8% against 10% chart data', async () => {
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
    expect(screen.getByText(/Original annual charge 48,00,000; current annual charge 52,80,000/)).toBeInTheDocument();

    const claims = screen.getByRole('table', { name: /Claimed percentages against the real 10%/ });
    const rows = within(claims).getAllByRole('row').map((r) => r.textContent);
    expect(rows).toContain('Supplier8%lower than the real 10%');
    expect(rows).toContain('Other sender4.5%lower than the real 10%');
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

  it('merges equal claims from one sender and shows the reason', async () => {
    page();
    await ready();
    const list = within(screen.getByRole('list', { name: 'Claims' }));
    const eight = list.getByText('8%').closest('li') as HTMLElement;
    expect(within(eight).getAllByRole('button')).toHaveLength(2);
    expect(eight).toHaveTextContent('Reason: leaves out the mandatory Dispatch line.');
  });

  it('shows the change diff of the 16:24 handoff stop', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(within(screen.getByRole('list', { name: /Clock stops of this task/ })).getByText(/16:24 IST/));
    const changes = await screen.findByRole('list', { name: 'Changes' });
    const owner = within(changes).getByText('Owner').closest('li') as HTMLElement;
    expect(within(owner).getByLabelText('Before')).toHaveTextContent('Arjun Mehta');
    expect(within(owner).getByLabelText('After')).toHaveTextContent('Nisha Paul');
    expect(within(changes).getByText('Accepted handoff')).toBeInTheDocument();
  });

  it('shows one calm empty state when the viewer has no access', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    const stops = within(screen.getByRole('list', { name: /Clock stops of this task/ })).getAllByRole('button');
    await user.click(stops[1]);
    expect(await screen.findByText('No access: nothing is shown')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Price' })).toBeNull();
  });

  it('groups rejected records by reason with plain words', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(screen.getByRole('button', { name: /Rejected records/ }));
    expect(screen.getByText('Document: other parent')).toBeInTheDocument();
    expect(screen.queryByText(/Next step \(0\)/)).toBeNull();
  });
});

describe('record sheet', () => {
  it('opens from a record ID and shows its fields', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    const verdictCard = screen.getByRole('region', { name: 'Price' });
    await user.click(within(verdictCard).getAllByRole('button', { name: 'Open record x644f190f879f' })[0]);
    const sheet = await screen.findByRole('dialog');
    expect(await within(sheet).findByText('Night shift renewal')).toBeInTheDocument();
    expect(within(sheet).getByText('kavya.rao@copperleaf.example')).toBeInTheDocument();
    expect(within(sheet).getByText('Table: mail')).toBeInTheDocument();
  });

  it('says so when a record is not visible', async () => {
    const user = userEvent.setup();
    page();
    await ready();
    await user.click(within(screen.getByRole('region', { name: 'Reserved' })).getByRole('button', { name: 'Open record x79d7179279ab' }));
    expect(await screen.findByText(/not visible to this viewer/)).toBeInTheDocument();
  });
});

describe('chat', () => {
  it('shows a model reply with its badge, then a blocked reply with guard reasons', async () => {
    const user = userEvent.setup();
    page();
    await ready();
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

  it('shows an error from the API in the thread', async () => {
    server.use(http.post('http://localhost:3000/api/chat', () => HttpResponse.json({ error: 'unauthorized' }, { status: 401 })));
    const user = userEvent.setup();
    page();
    await ready();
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
