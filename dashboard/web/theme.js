(() => {
  const key = 'ghost_user_theme_mode';
  const root = document.documentElement;
  const stored = () => {
    try {
      return localStorage.getItem(key);
    } catch {
      return null;
    }
  };
  const systemDark = () =>
    matchMedia('(prefers-color-scheme: dark)').matches;
  const effective = () => {
    const value = stored();
    if (value === 'dark' || value === 'light') return value;
    return systemDark() ? 'dark' : 'light';
  };
  window.ghostUserErrorMessage = (error) => {
    const raw = String(error && error.message ? error.message : error || '').trim();
    let text = raw;
    const prefix = /^(?:[A-Za-z_][A-Za-z0-9_.]*)?(?:Exception|Error):\s*/i;
    while (prefix.test(text)) text = text.replace(prefix, '').trim();
    if (error && error.name === 'SyntaxError') {
      return '서버 응답을 해석할 수 없습니다. 앱과 서버 버전이 맞는지 확인해 주세요.';
    }
    if (
      /Failed to fetch|NetworkError|Load failed|XMLHttpRequest|ERR_CONNECTION|ERR_NETWORK/i.test(
        raw,
      ) ||
      (error && error.name === 'TypeError')
    ) {
      return '로컬 서버에 연결할 수 없습니다. Ghost User 앱과 서버가 실행 중인지 확인한 뒤 다시 시도해 주세요.';
    }
    if (
      /^(?:not found|bad request|internal server error|unauthorized|forbidden|service unavailable|gateway timeout|http \d{3})$/i.test(
        text,
      )
    ) {
      return '요청을 처리하지 못했습니다. 다시 시도해 주세요.';
    }
    return text || '요청을 처리하지 못했습니다. 다시 시도해 주세요.';
  };
  function apply(mode) {
    if (mode === 'dark' || mode === 'light') root.dataset.theme = mode;
    else delete root.dataset.theme;
    const button = document.getElementById('themeToggle');
    if (!button) return;
    const dark = effective() === 'dark';
    const label = dark ? '라이트 모드로 전환' : '다크 모드로 전환';
    button.setAttribute('aria-label', label);
    button.title = label;
    button.textContent = dark ? '☀' : '☾';
  }
  apply(stored());
  document.addEventListener('DOMContentLoaded', () => {
    apply(stored());
    const button = document.getElementById('themeToggle');
    if (!button) return;
    button.addEventListener('click', () => {
      const next = effective() === 'dark' ? 'light' : 'dark';
      try {
        localStorage.setItem(key, next);
      } catch {}
      apply(next);
    });
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
      const value = stored();
      if (!value || value === 'system') apply(null);
    });
  });
})();
