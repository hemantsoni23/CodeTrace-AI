import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ThemeControl } from './ThemeControl';

describe('theme preference', () => {
  it('follows the system initially, supports explicit themes and leaves storage empty', () => {
    const { unmount } = render(<ThemeControl />);
    expect(document.documentElement.dataset.theme).toBe('system');
    fireEvent.change(screen.getByRole('combobox', { name: 'Theme' }), { target: { value: 'dark' } });
    expect(document.documentElement.dataset.theme).toBe('dark');
    fireEvent.change(screen.getByRole('combobox', { name: 'Theme' }), { target: { value: 'light' } });
    expect(document.documentElement.dataset.theme).toBe('light');
    expect(localStorage.length).toBe(0); expect(sessionStorage.length).toBe(0);
    unmount(); expect(document.documentElement.dataset.theme).toBeUndefined();
  });
});
