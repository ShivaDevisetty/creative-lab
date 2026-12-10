import { useRef, useState, type ReactNode } from 'react';
import { Download, File, FileUp, Play, Trash2 } from 'lucide-react';
import { api, fileUrl, notify, projectPath, readableBytes, useResource, type Media } from './data';
import { Button, Empty, ErrorState, Modal } from './ui';

const image = /\.(png|jpe?g|webp|gif|svg)$/i;
const audio = /\.(wav|mp3|m4a|flac)$/i;
const video = /\.(mp4|mov|webm|mkv)$/i;

export function Preview({ url, name, start, end }: { url: string; name: string; start?: number; end?: number }) {
  const time = { onLoadedMetadata: (event: React.SyntheticEvent<HTMLVideoElement>) => {
    if (start !== undefined && start < event.currentTarget.duration) event.currentTarget.currentTime = start;
  }, onTimeUpdate: (event: React.SyntheticEvent<HTMLVideoElement>) => {
    if (end !== undefined && event.currentTarget.currentTime >= end) event.currentTarget.pause();
  }};
  if (image.test(name)) return <img className="preview" src={url} alt={name} />;
  if (audio.test(name)) return <audio className="preview" controls src={url} aria-label={name} />;
  if (video.test(name)) return <video className="preview" controls playsInline src={url} aria-label={name} {...time} />;
  return <Empty title="Preview unavailable" detail="Download the file to open it with a compatible application." />;
}

export function Loading({ children, loading, error, retry }: { children: ReactNode; loading: boolean; error?: string; retry: () => void }) {
  if (loading) return <div aria-label="Loading" role="status" className="grid gap-3"><div className="skeleton" /><div className="skeleton" /></div>;
  if (error) return <ErrorState message={error} retry={retry} />;
  return <>{children}</>;
}

export function MediaLibrary({ slug, exports = false, feed = false, onAssetsChanged }: { slug: string; exports?: boolean; feed?: boolean; onAssetsChanged?: () => void }) {
  const folder = exports || feed ? 'exports' : 'source';
  const resource = useResource<Media[]>(projectPath(slug) + (folder === 'source' ? '/assets' : '/exports'));
  const [preview, setPreview] = useState('');
  const [remove, setRemove] = useState('');
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [report, setReport] = useState<unknown>(null);
  const upload = useRef<HTMLInputElement>(null);

  async function importFiles(files: FileList | File[]) {
    if (busy || !files.length) return;
    setBusy(true);
    let imported = 0;
    const failures: string[] = [];
    for (const file of Array.from(files)) {
      const data = new FormData();
      data.set('file', file);
      try { await api(projectPath(slug) + '/assets', 'POST', data); imported++; }
      catch (error) { failures.push(file.name + ' · ' + (error as Error).message); }
    }
    if (imported) {
      notify(imported + (imported === 1 ? ' asset imported' : ' assets imported'));
      onAssetsChanged?.();
    }
    if (failures.length) notify(failures.join('\n'), true);
    setBusy(false);
    resource.refresh();
  }
  async function validate() {
    setBusy(true);
    try { setReport(await api(projectPath(slug) + '/validate', 'POST')); notify('Technical validation complete'); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  async function deleteAsset() {
    setBusy(true);
    try { await api(projectPath(slug) + '/assets/' + encodeURIComponent(remove), 'DELETE'); setRemove(''); resource.refresh(); onAssetsChanged?.(); notify('Asset removed'); }
    catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  const items = (resource.data || []).filter(item => !feed || image.test(item.name));
  return <div className="stack">
    {folder === 'source' && <div className={'dropzone ' + (drag ? 'drag' : '')} onDragOver={event => { event.preventDefault(); setDrag(true); }}
      onDragLeave={() => setDrag(false)} onDrop={event => { event.preventDefault(); setDrag(false); void importFiles(event.dataTransfer.files); }}>
      <FileUp size={28} /><strong>Drop media here</strong><span className="muted">Images, video and audio up to 256 MiB per file.</span>
      <input ref={upload} hidden type="file" multiple accept="image/*,video/*,audio/*" onChange={event => {
        if (event.currentTarget.files) void importFiles(Array.from(event.currentTarget.files)); event.currentTarget.value = '';
      }} /><Button busy={busy} onClick={() => upload.current?.click()}>Choose files</Button>
    </div>}
    {exports && <div className="actions"><Button onClick={validate} busy={busy} disabled={!items.length}>Run technical validation</Button>
      <Button onClick={resource.refresh}>Refresh exports</Button></div>}
    <Loading {...resource} retry={resource.refresh}>
      {!items.length ? <Empty title={folder === 'source' ? 'No assets yet' : 'No exports yet'}
        detail={folder === 'source' ? 'Import media to use in this project.' : 'Complete a render to see its output here.'} /> :
        <div className={feed ? 'card-grid' : 'stack compact'}>{items.map(item => {
          const url = fileUrl(slug, folder, item.name);
          return feed ? <button key={item.name} className="panel feed-card" aria-label={'Preview ' + item.name} onClick={() => setPreview(item.name)}>
            <img loading="lazy" src={url} alt={item.name} /></button> :
            <div className="file-row" key={item.name}><File size={20} /><div className="grow break-all"><strong>{item.name}</strong><div className="muted">{readableBytes(item.bytes)}</div></div>
              <Button variant="ghost" aria-label={'Preview ' + item.name} onClick={() => setPreview(item.name)}><Play size={17} /></Button>
              <Button variant="ghost" asChild><a href={url + '?download=true'} aria-label={'Download ' + item.name}><Download size={17} /></a></Button>
              {folder === 'source' && <Button variant="ghost" aria-label={'Remove ' + item.name} onClick={() => setRemove(item.name)}><Trash2 size={17} /></Button>}</div>;
        })}</div>}
    </Loading>
    <Modal open={!!preview} onOpenChange={open => !open && setPreview('')} title={preview || 'Preview'} description="Local media preview">
      {preview && <Preview name={preview} url={fileUrl(slug, folder, preview)} />}
    </Modal>
    <Modal open={!!remove} onOpenChange={open => !open && setRemove('')} title="Remove asset?" description={remove + ' will be removed from the project.'}>
      <Button variant="danger" busy={busy} onClick={deleteAsset}>Remove asset</Button>
    </Modal>
    <Modal open={report !== null} onOpenChange={open => !open && setReport(null)} title="Technical validation" description="Visual review and license review are separate checks.">
      <pre>{JSON.stringify(report, null, 2)}</pre>
    </Modal>
  </div>;
}
