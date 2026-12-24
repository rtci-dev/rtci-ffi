// Copyright 2026 Brainwires. MIT OR Apache-2.0.

export interface EventRecord {
  handle: number;
  event: Record<string, unknown> | null;
  payload: Uint8Array;
}

export function encodeJsStr(value: string): Uint8Array;
export function decodeBatch(buf: Uint8Array | ArrayBuffer): EventRecord[];
export function findLibrary(explicitPath?: string): string;

export class RtciNativeEngine {
  static create(opts?: { libPath?: string; options?: Record<string, unknown> }): Promise<RtciNativeEngine>;
  lastError(fallback?: number): string;
  buildId(): string;
  capabilities(kind: "audio" | "video", sender?: boolean): Record<string, unknown> | null;
  createPeerConnection(config?: Record<string, unknown>): number;
  createDataChannel(pc: number, init?: Record<string, unknown>): { channel: number; id: number | null };
  createOffer(pc: number, iceRestart?: boolean): string;
  createAnswer(pc: number): string;
  setLocalDescription(pc: number, type: string, sdp: string): void;
  setRemoteDescription(pc: number, type: string, sdp: string): number;
  addIceCandidate(pc: number, cand: Record<string, unknown>): number;
  sendDataChannel(pc: number, channel: number, data: string | Uint8Array): number;
  getStats(pc: number): Record<string, unknown>[];
  answerGate(ticket: number, allow: boolean, message?: string): void;
  waitEvents(timeoutMs?: number): EventRecord[];
  closePeerConnection(pc: number): void;
  close(): void;
}
