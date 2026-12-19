import { useEffect, useState } from 'react';

type Theme = 'system' | 'light' | 'dark';

export function ThemeControl() {
  const [theme, setTheme] = useState<Theme>('system');
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    return () => { delete document.documentElement.dataset.theme; };
  }, [theme]);
  return <label className="theme-control">Theme<select value={theme} onChange={event => setTheme(event.target.value as Theme)}>
    <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
  </select></label>;
}
