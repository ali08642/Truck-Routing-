import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { TripForm } from './TripForm';

afterEach(cleanup);

describe('TripForm', () => {
  it('submits the selected global checkpoint spacing', () => {
    const onSubmit = vi.fn();
    render(<TripForm onSubmit={onSubmit} isLoading={false} />);

    fireEvent.click(screen.getByRole('button', { name: '25 mi' }));
    fireEvent.click(screen.getByRole('button', { name: /Analyze routes/i }));

    expect(onSubmit).toHaveBeenCalledOnce();
    expect(onSubmit.mock.calls[0][0].spacing_miles).toBe(25);
  });

  it('shows resolved geocoder labels without replacing the entered query', () => {
    render(
      <TripForm
        onSubmit={vi.fn()}
        isLoading={false}
        initialOrigin="Springfield"
        resolvedOrigin="Springfield, Missouri, United States"
      />
    );

    expect((screen.getByLabelText('Origin') as HTMLInputElement).value).toBe('Springfield');
    expect(screen.getByText('Using: Springfield, Missouri, United States')).toBeTruthy();
  });
});
