import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import Login from '@/app/login/page';

describe('login form', () => {
  it('shows no error on a first visit', async () => {
    render(await Login({ searchParams: Promise.resolve({}) }));
    expect(screen.getByLabelText('Password')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('shows the error state after a wrong password', async () => {
    render(await Login({ searchParams: Promise.resolve({ error: '1' }) }));
    expect(screen.getByRole('alert')).toHaveTextContent('Wrong password.');
    expect(screen.getByLabelText('Password')).toHaveAttribute('aria-invalid', 'true');
  });
});
