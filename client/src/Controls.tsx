import { useRef, useState } from 'react';
import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Inbox, LoaderCircle, RefreshCw } from 'lucide-react';
import { describeError } from './native';

export function Button({ primary, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return <button type="button" className={'button button-small button-' + (primary ? 'primary' : 'secondary')} {...props} />;
}

export function Refresh({ loading, refresh }: { loading: boolean; refresh: () => void }) {
  return <Button disabled={loading} onClick={refresh}><RefreshCw size={14} className={loading ? 'spin' : ''} />刷新</Button>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty"><Inbox size={26} strokeWidth={1.4} />{children}</div>;
}

export function useAction() {
  const locked = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  function reset() { setError(''); setMessage(''); }
  async function run(action: () => Promise<string | void>) {
    if (locked.current) return;
    locked.current = true;
    reset();
    setBusy(true);
    try {
      const info = await action();
      if (info) setMessage(info);
    } catch (e) {
      setError(describeError(e).message);
    } finally {
      locked.current = false;
      setBusy(false);
    }
  }
  const notice = error ? <p className="error" role="alert">{error}</p>
    : message ? <p className="success" role="status">{message}</p>
    : busy ? <div className="row muted"><LoaderCircle className="spin" size={14} />正在处理…</div> : null;
  return { run, busy, notice, reset };
}
