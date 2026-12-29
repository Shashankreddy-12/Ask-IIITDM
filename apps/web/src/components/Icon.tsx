const paths = {
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  fill: 'M19 6v8H5m5-5-5 5 5 5',
  calendar: 'M7 3v4m10-4v4M3 10h18M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2M7 14h2m4 0h2m-8 3.5h2',
  book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  paper: 'M14 3H5v18h14V8l-5-5v5h5M9 12h6m-6 4h5',
  info: 'M12 21a9 9 0 1 0 0-18 9 9 0 1 0 0 18M12 11v5m0-9v.5',
  close: 'M6 6l12 12M6 18 18 6',
  edit: 'M14 5l5 5M4 20l5-1L21 7l-4-4L5 15z',
  plus: 'M12 4v16M4 12h16',
  error: 'M12 8v5m0 3v.1M12 3 1.8 21h20.4L12 3Z',
}

export function Icon({ name, size = 19 }: { name: keyof typeof paths; size?: number }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
    <path d={paths[name]} />
  </svg>
}
