import { createTheme } from '@mantine/core'

export const theme = createTheme({
  colors: {
    deviceBlue: [
      '#eaf5ff',
      '#d5eaff',
      '#acd4ff',
      '#81bdff',
      '#5ba5f2',
      '#438ed8',
      '#3479be',
      '#28639d',
      '#1e4c78',
      '#153654',
    ],
  },
  primaryColor: 'deviceBlue',
  primaryShade: { light: 6, dark: 5 },
  defaultRadius: 'md',
  fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
  headings: {
    fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif',
    fontWeight: '700',
    textWrap: 'balance',
  },
  components: {
    Badge: {
      defaultProps: { variant: 'light', radius: 'sm' },
    },
    Button: {
      defaultProps: { radius: 'md' },
    },
    Paper: {
      defaultProps: { radius: 'lg' },
      styles: {
        root: {
          backgroundColor: 'var(--app-surface)',
          borderColor: 'var(--app-border)',
        },
      },
    },
    PasswordInput: {
      defaultProps: { radius: 'md' },
    },
    Select: {
      defaultProps: { radius: 'md' },
    },
    TextInput: {
      defaultProps: { radius: 'md' },
    },
    Textarea: {
      defaultProps: { radius: 'md' },
    },
  },
})
