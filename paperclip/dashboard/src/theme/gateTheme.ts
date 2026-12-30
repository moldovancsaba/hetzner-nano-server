import { createPublicBrandTheme } from '@sovereignsquad/gds/client';

// The access gate's look: a near-black pill button on a light grey page.
const ink = '#111111';
const grey = '#f7f7f7';

export const gateTheme = createPublicBrandTheme({
  canvas: grey,
  overrides: {
    other: { gdsCssVariables: { '--gds-neutral-page': grey, '--gds-neutral-panel': '#ffffff' } },
    primaryColor: 'ink',
    primaryShade: 9,
    colors: { ink: ['#f5f5f5', '#e7e7e7', '#cdcdcd', '#b2b2b2', '#9a9a9a', '#8b8b8b', '#626262', '#4a4a4a', '#2e2e2e', ink] },
    components: { Button: { defaultProps: { radius: 'var(--gds-radius-pill)' } } },
  },
});
