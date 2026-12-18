tailwind.config = {
  theme: {
    extend: {
      fontFamily: {
        sans: ['DM Sans', 'system-ui', 'sans-serif'],
        display: ['Plus Jakarta Sans', 'DM Sans', 'system-ui', 'sans-serif'],
        mono: ['IBM Plex Mono', 'ui-monospace', 'monospace'],
      },
      colors: {
        ink: '#0B0B0D',
        paper: '#FFFFFF',
        bone: '#F6F6F4',
        figblue: '#0D99FF',
        figviolet: '#7C5CFF',
        figmint: '#00C97E',
        figcoral: '#FF3B6B',
        figamber: '#FFD000',
        figorange: '#FF5A2C',
      },
      boxShadow: {
        stamp: '0 6px 0 0 #0B0B0D',
        stampsm: '0 4px 0 0 #0B0B0D',
        stamplg: '0 10px 0 0 #0B0B0D',
        panel: '0 28px 70px -18px rgba(11, 11, 13, 0.34)',
      },
    },
  },
};
