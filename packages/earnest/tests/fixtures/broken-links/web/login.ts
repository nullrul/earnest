// Sign-in messages for the auth service.

// [impl->shop-req-2~1]
export function notice(minutes: number): string {
  return `Try again in ${minutes} minutes.`;
}

/* [impl->shop-req-5~1] */
export function audit(member: string): string {
  return `${member} signed in.`;
}

// [impl->shop-req-2]
export function banner(): string {
  return "Too many attempts // wait a minute.";
}
