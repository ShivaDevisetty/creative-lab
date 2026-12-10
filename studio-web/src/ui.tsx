import * as Dialog from '@radix-ui/react-dialog';
import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';
import { AlertCircle, LoaderCircle, X } from 'lucide-react';
import { useRef, type ComponentProps, type ReactNode } from 'react';

function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)); }

const variants = cva('button', {
  variants: { variant: { primary: 'primary', secondary: 'secondary', ghost: 'ghost', danger: 'danger' } },
  defaultVariants: { variant: 'secondary' },
});

export function Button({ asChild, variant, busy, className, disabled, children, ...props }:
  ComponentProps<'button'> & VariantProps<typeof variants> & { asChild?: boolean; busy?: boolean }) {
  const Component = asChild ? Slot : 'button';
  return <Component {...props} className={cn(variants({ variant }), className)} disabled={disabled || busy} aria-busy={busy || undefined}>
    {asChild ? children : <>{busy && <LoaderCircle className="spin" size={16} aria-hidden />}{children}</>}
  </Component>;
}

export function Modal({ title, description, children, open, onOpenChange }: {
  title: string; description: string; children: ReactNode; open: boolean; onOpenChange: (open: boolean) => void;
}) {
  const opener = useRef<HTMLElement | null>(null);
  return <Dialog.Root open={open} onOpenChange={onOpenChange}>
    <Dialog.Portal><Dialog.Overlay className="overlay" /><Dialog.Content className="modal"
      onOpenAutoFocus={() => { opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null; }}
      onCloseAutoFocus={event => {
        if (opener.current?.isConnected && !opener.current.matches(':disabled')) {
          event.preventDefault();
          opener.current.focus();
        } else {
          event.preventDefault();
          document.getElementById('workspace-content')?.focus();
        }
      }}>
      <div className="flex items-center justify-between gap-4"><Dialog.Title>{title}</Dialog.Title>
        <Dialog.Close asChild><Button type="button" variant="ghost" aria-label="Close"><X size={18} /></Button></Dialog.Close></div>
      <Dialog.Description className="muted mb-4">{description}</Dialog.Description>{children}
    </Dialog.Content></Dialog.Portal>
  </Dialog.Root>;
}

export function Loading({ children, loading, error, retry }: { children: ReactNode; loading: boolean; error?: string; retry: () => void }) {
  if (loading) return <Skeleton />;
  if (error) return <ErrorState message={error} retry={retry} />;
  return <>{children}</>;
}

export function Skeleton() {
  return <div aria-label="Loading content" role="status" className="stack compact"><div className="skeleton" /><div className="skeleton" /></div>;
}

export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>;
}

export function Empty({ title, detail, children }: { title: string; detail: string; children?: ReactNode }) {
  return <div className="empty"><strong>{title}</strong><p>{detail}</p>{children}</div>;
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="error" role="alert"><AlertCircle size={17} /><span>{message}</span>
    {retry && <Button onClick={retry}>Try again</Button>}</div>;
}
