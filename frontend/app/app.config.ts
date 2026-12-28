const file = 'i-lucide-file-code'

export default defineAppConfig({
  ui: {
    colors: { primary: 'petrol', neutral: 'slate' },
    prose: {
      codeIcon: { py: file, md: 'i-lucide-file-text', output: 'i-lucide-terminal' },
      codeCollapse: { variants: { open: { false: { root: 'max-h-[22rem] print:max-h-none print:[&_pre]:max-h-none print:[&_pre]:overflow-visible' } } } }
    }
  }
})
