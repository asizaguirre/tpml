import type { Metadata } from 'next';
import './globals.css';

export const metadata: Metadata = {
  title: 'Tráfego Pago - Painel de Controle',
  description: 'Painel de controle para gestão de tráfego pago, orgânico e pagamentos Pix',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="pt-BR">
      <body className="min-h-screen bg-gray-50">{children}</body>
    </html>
  );
}