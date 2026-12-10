import { useDeferredValue, useEffect, useRef, useState } from 'react';
import { Download, File, FileUp, Play, Trash2 } from 'lucide-react';
import { api, fileUrl, notify, projectPath, readableBytes, useResource, type Media } from './data';
import { Button, Empty, Field, Loading, Modal } from './ui';

const image = /\.(png|jpe?g|webp|gif|svg)$/i;
const audio = /\.(wav|mp3|m4a|flac)$/i;
const video = /\.(mp4|mov|webm|mkv)$/i;

export function Preview({ url, name, start, end }: { url: string; name: string; start?: number; end?: number }) {
  const player = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState('');
  const fail = () => setFailed(url);
  useEffect(() => {
    const element = player.current;
    if (element?.readyState && start !== undefined && element.paused && start < element.duration) element.currentTime = start;
  }, [start]);
  const time = { onLoadedMetadata: (event: React.SyntheticEvent<HTMLVideoElement>) => {
    if (start !== undefined && start < event.currentTarget.duration) event.currentTarget.currentTime = start;
  }, onPlay: (event: React.SyntheticEvent<HTMLVideoElement>) => {
    const element = event.currentTarget;
    if (start !== undefined && end !== undefined && (element.currentTime < start || element.currentTime >= end)
        && start < element.duration) element.currentTime = start;
  }, onTimeUpdate: (event: React.SyntheticEvent<HTMLVideoElement>) => {
    if (end !== undefined && event.currentTarget.currentTime >= end) event.currentTarget.pause();
  }};
  if (failed !== url) {
    if (image.test(name)) return <img className="preview" src={url} alt={name} onError={fail} />;
    if (audio.test(name)) return <audio className="preview" controls preload="metadata" src={url} aria-label={name} onError={fail} />;
    if (video.test(name)) return <video ref={player} className="preview" controls preload="metadata" playsInline src={url} aria-label={name} onError={fail} {...time} />;
  }
  return <Empty title="Preview unavailable" detail="Open the downloaded file with a compatible player.">
    <Button asChild><a href={url + '?download=true'}><Download size={16} /> Download file</a></Button>
  </Empty>;
}

function sendUpload(path: string, file: File, progress: (fraction: number | null) => void) {
  return new Promise<void>((resolve, reject) => {
    const body = new FormData();
    body.set('file', file);
    const request = new XMLHttpRequest();
    request.open('POST', '/api' + path);
    request.setRequestHeader('X-Studio-Request', '1');
    request.responseType = 'json';
    request.upload.onprogress = event => progress(event.lengthComputable ? event.loaded / event.total : null);
    request.upload.onload = () => progress(null);
    request.onerror = () => reject(new Error('The local upload connection was interrupted. Try again.'));
    request.onload = () => {
      if (request.status === 201) resolve();
      else reject(new Error(typeof request.response?.detail === 'string' ? request.response.detail : 'The upload failed.'));
    };
    request.send(body);
  });
}

export function MediaLibrary({ slug, exports = false, feed = false, onAssetsChanged }: { slug: string; exports?: boolean; feed?: boolean; onAssetsChanged?: () => void }) {
  const folder = exports || feed ? 'exports' : 'source';
  const resource = useResource<Media[]>(projectPath(slug) + (folder === 'source' ? '/assets' : '/exports'));
  const [preview, setPreview] = useState('');
  const [inspected, inspect] = useState('');
  const details = useResource<{ bytes: number; sha256: string; duration: string | null; streams: object[]; duplicates: string[]; documents: string[]; duplicate_scan_limited: boolean }>(
    inspected ? projectPath(slug) + '/asset-info/' + encodeURIComponent(inspected) : null,
  );
  const [remove, setRemove] = useState('');
  const [busy, setBusy] = useState(false);
  const [drag, setDrag] = useState(false);
  const [search, setSearch] = useState('');
  const [limit, setLimit] = useState(40);
  const [uploadState, setUploadState] = useState<{ name: string; index: number; total: number; fraction: number | null }>();
  const filter = useDeferredValue(search.trim().toLowerCase());
  const [report, setReport] = useState<unknown>(null);
  const upload = useRef<HTMLInputElement>(null);

  async function importFiles(files: FileList | File[]) {
    if (busy || !files.length) return;
    setBusy(true);
    let imported = 0;
    const failures: string[] = [];
    for (const [index, file] of Array.from(files).entries()) {
      if (!file.size || file.size > 256 * 1024 * 1024) {
        failures.push(file.name + ' · Choose a file between 1 byte and 256 MiB.');
        continue;
      }
      const status = { name: file.name, index: index + 1, total: files.length };
      setUploadState({ ...status, fraction: null });
      try {
        await sendUpload(projectPath(slug) + '/assets', file, fraction => setUploadState({ ...status, fraction }));
        imported++;
      } catch (error) { failures.push(file.name + ' · ' + (error as Error).message); }
    }
    setUploadState(undefined);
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
  async function useExport(name: string) {
    setBusy(true);
    try {
      await api(projectPath(slug) + '/exports/' + encodeURIComponent(name) + '/use', 'POST', {});
      notify('Export copied to project assets');
      onAssetsChanged?.();
    } catch (error) { notify((error as Error).message, true); }
    finally { setBusy(false); }
  }
  const items = (resource.data || []).filter(item => !feed || image.test(item.name));
  const visible = items.filter(item => item.name.toLowerCase().includes(filter));
  return <div className="stack">
    {folder === 'source' && <div className={'dropzone ' + (drag ? 'drag' : '')} onDragOver={event => { event.preventDefault(); setDrag(true); }}
      onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDrag(false); }} onDrop={event => { event.preventDefault(); setDrag(false); void importFiles(event.dataTransfer.files); }}>
      <FileUp size={28} /><strong>Drop media here</strong><span className="muted">Images, video and audio up to 256 MiB per file.</span>
      <input ref={upload} hidden type="file" multiple accept="image/*,video/*,audio/*" onChange={event => {
        if (event.currentTarget.files) void importFiles(Array.from(event.currentTarget.files)); event.currentTarget.value = '';
      }} /><Button busy={busy} onClick={() => upload.current?.click()}>Choose files</Button>
    </div>}
    {uploadState && <section className="panel stack compact">
      <p className="muted break-all" role="status">{uploadState.fraction === null ? 'Checking file' : 'Uploading file'} {uploadState.index} of {uploadState.total} · {uploadState.name}</p>
      <progress aria-label="File upload progress" max={1} value={uploadState.fraction ?? undefined} />
    </section>}
    {exports && <div className="actions"><Button onClick={validate} busy={busy} disabled={!items.length}>Run technical validation</Button>
      <Button onClick={resource.refresh} busy={resource.refreshing}>Refresh exports</Button></div>}
    {!!items.length && <div className="panel actions media-filter"><Field label={feed ? 'Filter feed' : 'Filter files'}>
      <input type="search" value={search} onChange={event => { setSearch(event.target.value); setLimit(40); }} />
    </Field><span className="muted" role="status">{visible.length} {visible.length === 1 ? 'file' : 'files'}</span></div>}
    <Loading {...resource} retry={resource.refresh}>
      {!items.length ? <Empty title={folder === 'source' ? 'No assets yet' : 'No exports yet'}
        detail={folder === 'source' ? 'Import media to use in this project.' : 'Complete a render to see its output here.'} /> :
        !visible.length ? <Empty title="No matching files" detail="Try another search term." /> :
        <div className={feed ? 'card-grid' : 'stack compact'}>{visible.slice(0, limit).map(item => {
          const url = fileUrl(slug, folder, item.name);
          return feed ? <button key={item.name} className="panel feed-card" aria-label={'Preview ' + item.name} onClick={() => setPreview(item.name)}>
            <img loading="lazy" src={url} alt={item.name} /></button> :
            <div className="file-row" key={item.name}><File size={20} /><div className="grow break-all"><strong>{item.name}</strong><div className="muted">{readableBytes(item.bytes)}</div></div>
              <Button variant="ghost" title="Preview" aria-label={'Preview ' + item.name} onClick={() => setPreview(item.name)}><Play size={17} /></Button>
              <Button variant="ghost" asChild><a href={url + '?download=true'} title="Download" aria-label={'Download ' + item.name}><Download size={17} /></a></Button>
              {exports && /\.(png|jpe?g|webp|gif|mp4|mov|mkv|webm|wav|mp3|m4a|flac)$/i.test(item.name) &&
                <Button variant="ghost" disabled={busy} aria-label={'Use as asset: ' + item.name} onClick={() => useExport(item.name)}>Use as asset</Button>}
              {folder === 'source' && <><Button variant="ghost" aria-label={'Details: ' + item.name} onClick={() => inspect(item.name)}>Details</Button>
                <Button variant="ghost" title="Remove" aria-label={'Remove ' + item.name} onClick={() => setRemove(item.name)}><Trash2 size={17} /></Button></>}</div>;
        })}</div>}
    </Loading>
    {visible.length > limit && <div><Button onClick={() => setLimit(value => value + 40)}>Show more files</Button></div>}
    <Modal open={!!preview} onOpenChange={open => !open && setPreview('')} title={preview || 'Preview'} description="Local media preview">
      {preview && <Preview name={preview} url={fileUrl(slug, folder, preview)} />}
    </Modal>
    <Modal open={!!inspected} onOpenChange={open => !open && inspect('')} title={inspected || 'Asset details'} description="Measured media properties and project references">
      <Loading {...details} retry={details.refresh}>{details.data && <div className="stack compact">
        <p>{readableBytes(details.data.bytes)}{details.data.duration ? ' · ' + details.data.duration + ' seconds' : ''}</p>
        <p className="break-all">SHA-256 {details.data.sha256}</p>
        <p>Used in {details.data.documents.join(', ') || 'no saved documents'}</p>
        <p>Matching files {details.data.duplicates.join(', ') || 'none found'}{details.data.duplicate_scan_limited && ' · scan limit reached'}</p>
        <pre>{JSON.stringify(details.data.streams, null, 2)}</pre>
      </div>}</Loading>
    </Modal>
    <Modal open={!!remove} onOpenChange={open => !open && setRemove('')} title="Remove asset?" description={remove + ' will be removed from the project.'}>
      <Button variant="danger" busy={busy} onClick={deleteAsset}>Remove asset</Button>
    </Modal>
    <Modal open={report !== null} onOpenChange={open => !open && setReport(null)} title="Technical validation" description="Visual review and license review are separate checks.">
      <pre>{JSON.stringify(report, null, 2)}</pre>
    </Modal>
  </div>;
}
