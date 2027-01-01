import { AuthShell, GdsProvider, GdsStack, SemanticButton, TextInput } from '@sovereignsquad/gds/client';
import { gateTheme } from './theme/gateTheme';

// The access gate's sign-in page. scripts/build-login.mjs renders it to plain HTML: the gate allows no scripts.
export function Login({ refused }: { refused: boolean }) {
  return <GdsProvider theme={gateTheme}><AuthShell title="Paperclip" description="Enter your Pandora secret to open Paperclip." skipLink={false} contentVerticalAlign="center"
    error={refused ? 'That is not the secret.' : undefined}>
    <form method="post" action="/_access/login"><GdsStack gap="stack-gap-loose">
      <TextInput id="secret" name="secret" type="password" label="Secret" autoComplete="current-password" required withAsterisk={false} autoFocus />
      <SemanticButton action="login" label="Open" type="submit" fullWidth />
    </GdsStack></form>
  </AuthShell></GdsProvider>;
}
