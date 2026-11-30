import { useEffect, useRef, useState } from 'react';
import { useAuth } from '@clerk/nextjs';

// Vercel caps request bodies at 4.5 MB. At 32 kbps that is roughly 18 minutes,
// so stop automatically at 15 minutes to stay safely under the limit.
const AUDIO_BITS_PER_SECOND = 32_000;
const MAX_RECORDING_SECONDS = 15 * 60;

const CANDIDATE_TYPES: [string, string][] = [
    ['audio/webm;codecs=opus', 'webm'],
    ['audio/webm', 'webm'],
    ['audio/mp4', 'mp4'], // Safari
    ['audio/ogg;codecs=opus', 'ogg'],
];

function pickMimeType(): [string, string] | null {
    if (typeof MediaRecorder === 'undefined') return null;
    for (const [type, ext] of CANDIDATE_TYPES) {
        if (MediaRecorder.isTypeSupported(type)) return [type, ext];
    }
    return ['', 'webm'];
}

function formatTime(totalSeconds: number) {
    const m = Math.floor(totalSeconds / 60);
    const s = totalSeconds % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
}

type Status = 'idle' | 'recording' | 'transcribing';

export default function VoiceRecorder({ onTranscript }: { onTranscript: (text: string) => void }) {
    const { getToken } = useAuth();
    const [status, setStatus] = useState<Status>('idle');
    const [seconds, setSeconds] = useState(0);
    const [error, setError] = useState('');

    const recorderRef = useRef<MediaRecorder | null>(null);
    const chunksRef = useRef<Blob[]>([]);
    const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

    useEffect(() => {
        return () => {
            if (timerRef.current) clearInterval(timerRef.current);
            const rec = recorderRef.current;
            if (rec && rec.state !== 'inactive') rec.stop();
        };
    }, []);

    async function startRecording() {
        setError('');
        const picked = pickMimeType();
        if (!picked || !navigator.mediaDevices?.getUserMedia) {
            setError('Audio recording is not supported in this browser.');
            return;
        }
        const [mimeType, ext] = picked;

        let stream: MediaStream;
        try {
            stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        } catch {
            setError('Microphone access was denied. Allow it in your browser settings and try again.');
            return;
        }

        const recorder = new MediaRecorder(stream, {
            ...(mimeType ? { mimeType } : {}),
            audioBitsPerSecond: AUDIO_BITS_PER_SECOND,
        });
        chunksRef.current = [];
        recorder.ondataavailable = (e) => {
            if (e.data.size > 0) chunksRef.current.push(e.data);
        };
        recorder.onstop = () => {
            stream.getTracks().forEach((t) => t.stop());
            if (timerRef.current) clearInterval(timerRef.current);
            const blob = new Blob(chunksRef.current, { type: recorder.mimeType || mimeType || 'audio/webm' });
            void transcribe(blob, ext);
        };

        recorderRef.current = recorder;
        recorder.start(1000);
        setSeconds(0);
        setStatus('recording');
        timerRef.current = setInterval(() => {
            setSeconds((s) => {
                if (s + 1 >= MAX_RECORDING_SECONDS) stopRecording();
                return s + 1;
            });
        }, 1000);
    }

    function stopRecording() {
        const rec = recorderRef.current;
        if (rec && rec.state !== 'inactive') rec.stop();
    }

    async function transcribe(blob: Blob, ext: string) {
        setStatus('transcribing');
        try {
            const jwt = await getToken();
            if (!jwt) throw new Error('Authentication required');

            const form = new FormData();
            form.append('audio', blob, `recording.${ext}`);

            const res = await fetch('/api/transcribe', {
                method: 'POST',
                headers: { Authorization: `Bearer ${jwt}` },
                body: form,
            });
            if (!res.ok) {
                const body = await res.json().catch(() => null);
                throw new Error(body?.detail || `Transcription failed (${res.status})`);
            }
            const { text } = await res.json();
            if (text) onTranscript(text);
        } catch (err) {
            setError(err instanceof Error ? err.message : 'Transcription failed');
        } finally {
            setStatus('idle');
        }
    }

    return (
        <div className="flex flex-wrap items-center gap-3">
            {status === 'recording' ? (
                <button
                    type="button"
                    onClick={stopRecording}
                    className="inline-flex items-center gap-2 bg-red-600 hover:bg-red-700 text-white font-medium py-2 px-4 rounded-lg transition-colors"
                >
                    <span className="h-2.5 w-2.5 rounded-full bg-white animate-pulse" />
                    Stop recording ({formatTime(seconds)})
                </button>
            ) : (
                <button
                    type="button"
                    onClick={startRecording}
                    disabled={status === 'transcribing'}
                    className="inline-flex items-center gap-2 bg-gray-700 hover:bg-gray-800 disabled:bg-gray-400 text-white font-medium py-2 px-4 rounded-lg transition-colors"
                >
                    🎙️ {status === 'transcribing' ? 'Transcribing...' : 'Dictate notes'}
                </button>
            )}
            {error && <span className="text-sm text-red-600 dark:text-red-400">{error}</span>}
        </div>
    );
}
