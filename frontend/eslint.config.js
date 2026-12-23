import typescript from '@typescript-eslint/eslint-plugin'
import hooks from 'eslint-plugin-react-hooks'

export default [
  { ignores: ['dist'] },
  ...typescript.configs['flat/recommended'].map((config) => ({ files: ['**/*.{ts,tsx}'], ...config })),
  {
    files: ['src/**/*.{ts,tsx}'],
    plugins: { 'react-hooks': hooks },
    rules: {
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'error',
      'no-console': 'error',
      'no-empty': 'error',
      'no-useless-escape': 'error',
      'no-fallthrough': 'error',
      eqeqeq: ['error', 'smart'],
      '@typescript-eslint/no-explicit-any': 'error',
    },
  },
]
