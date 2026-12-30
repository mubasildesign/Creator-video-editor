#!/usr/bin/env python3
"""Make a locally timed transcript without sending source media to an API."""
import argparse
import json
from pathlib import Path

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video',type=Path)
    parser.add_argument('--model',required=True,help='Local Faster Whisper model directory or cached model ID')
    parser.add_argument('--language',help='Language code, or omit for local language detection')
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        parser.error('Install faster-whisper, or use an existing word-timed local transcript.')
    model=WhisperModel(args.model,device='cpu',compute_type='int8',local_files_only=True)
    segments,info=model.transcribe(str(args.video),language=args.language,word_timestamps=True,beam_size=5)
    result={'language':info.language,'segments':[]}
    for segment in segments:
        result['segments'].append({
            'start':round(segment.start,3),'end':round(segment.end,3),'text':segment.text.strip(),
            'words':[{'start':round(w.start,3),'end':round(w.end,3),'text':w.word.strip(),
                      'confidence':round(w.probability,3)}
                     for w in segment.words or [] if w.start is not None and w.end is not None]
        })
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

if __name__=='__main__':
    main()
