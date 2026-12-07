export type Dataset = { id: string; name: string };
export type LabEvent = {
  id: string;
  dataset_id: string;
  session_key: string;
  occurred_at: string;
  event_type: string;
  source_ip: string | null;
  username: string | null;
  simulated_success: boolean | null;
};

export class ApiError extends Error {
  constructor(public status: number) {
    super(`Request failed (${status}).`);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, init);
  if (!response.ok) throw new ApiError(response.status);
  return response.status === 204 ? undefined as T : response.json();
}
