// Sign-in messages for the auth service.

export function notice(minutes: number): string {
  return `Try again in ${minutes} minutes.`;
}

export function audit(member: string): string {
  return `${member} signed in.`;
}
