import { useId, useState, type CSSProperties, type ReactNode } from 'react';
import { PanelRightClose, PanelRightOpen } from 'lucide-react';
import { preferences, useStudio } from './data';
import { Button, Field } from './ui';

export function EditorPanels({ children }: { children: [ReactNode, ReactNode] }) {
  const [visible, setVisible] = useState(true);
  const [draftWidth, setDraftWidth] = useState<number | null>(null);
  const width = useStudio(state => state.prefs.inspector_width);
  const inspector = useId();
  const saveWidth = () => {
    if (draftWidth !== null && draftWidth !== width) preferences({ inspector_width: draftWidth });
    setDraftWidth(null);
  };
  return <div className="editor-frame" style={{ '--local-inspector-width': (draftWidth ?? width) + 'px' } as CSSProperties}>
    <div className="editor-chrome">
      <Button type="button" variant="ghost" aria-expanded={visible} aria-controls={inspector} onClick={() => setVisible(!visible)}>
        {visible ? <PanelRightClose size={16} aria-hidden /> : <PanelRightOpen size={16} aria-hidden />}
        {visible ? 'Hide inspector' : 'Show inspector'}
      </Button>
      {visible && <details className="editor-resize"><summary>Resize inspector</summary>
        <Field label="Editor inspector width"><input type="range" min={220} max={420} step={10} value={draftWidth ?? width}
          onChange={event => setDraftWidth(Number(event.target.value))} onPointerUp={saveWidth} onBlur={saveWidth} /></Field>
      </details>}
    </div>
    <div className={'editor-grid' + (visible ? '' : ' inspector-hidden')}>
      <div className="editor-stage">{children[0]}</div>
      <div id={inspector} className="editor-inspector" hidden={!visible}>{children[1]}</div>
    </div>
  </div>;
}
