import PolicyPage, { Contact } from '../components/Legal/PolicyPage'

export default function Refunds() {
  return (
    <PolicyPage title="Refund and cancellation policy">
      <h2>Cancelling</h2>
      <p>Cancel Legendary Pro anytime from the Pro page (Manage subscription). Pro stays on until the end of the period you already paid for and does not renew.</p>
      <h2>Refunds</h2>
      <ul>
        <li>If you were charged by mistake, charged twice, or Pro didn&apos;t unlock after you paid, write to us within 14 days and we&apos;ll refund that charge.</li>
        <li>Otherwise, payments for a period that has started are not refunded, because the research is available as soon as you pay.</li>
        <li>Refunds go back to the card you paid with. Your bank may take 5 to 10 business days to show them.</li>
      </ul>
      <h2>Contact</h2>
      <p>Refund requests: <Contact />. Include the email you signed in with.</p>
    </PolicyPage>
  )
}
