// Sign-in messages for the auth service.

// [impl->shop-req-2]
export function notice(minutes: number): string {
  return `Try again in ${minutes} minutes.`;
}

/* [impl->shop-req-5] */
export function audit(member: string): string {
  return `${member} signed in.`;
}
