import { createPublicBrandTheme } from '@sovereignsquad/gds/client';

// The access gate's look: a near-black pill button on a light grey page.
const page = 'var(--mantine-color-gray-0)';

export const gateTheme = createPublicBrandTheme({
  overrides: {
    other: { gdsCssVariables: { '--gds-neutral-page': page, '--gds-bg-page': page, '--gds-bg-canvas': page, '--gds-neutral-panel': 'var(--mantine-color-white)' } },
    primaryColor: 'dark',
    primaryShade: 9,
    components: { Button: { defaultProps: { radius: 'var(--gds-radius-pill)' } } },
  },
});
