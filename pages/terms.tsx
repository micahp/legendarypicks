import PolicyPage, { Contact, SELLER } from '../components/Legal/PolicyPage'

export default function Terms() {
  return (
    <PolicyPage title="Terms of use">
      <p>Legendary Picks is run by {SELLER}. By using the site or buying Legendary Pro you agree to these terms.</p>
      <h2>What Legendary Picks is</h2>
      <p>Legendary Picks publishes sports scores, stories, statistics, historical prop lines and model projections for information and entertainment. It is not a sportsbook. We do not take bets, hold funds for wagering or tell you what to bet. Past results do not predict future ones, and you are responsible for any decision you make with what you read here.</p>
      <h2>Legendary Pro</h2>
      <ul>
        <li>Pro is a subscription: $9.99 a month or $79.99 a year, plus any sales tax shown at checkout.</li>
        <li>It renews automatically at the end of each period until you cancel. You can cancel anytime from the Pro page; you keep Pro until the end of the period you paid for.</li>
        <li>Payments are processed by Stripe. We never see or store your card number.</li>
        <li>Pro unlocks research for the sports, providers and dates the site covers at the time. Coverage can change as data sources change.</li>
        <li>Your Pro access belongs to the account you signed in with and may not be shared or resold.</li>
      </ul>
      <h2>Your account</h2>
      <p>You sign in with a one-time code sent to your email or phone. Keep access to that inbox or number secure. You can delete your account from the app; deleting it does not cancel a subscription, so cancel first.</p>
      <h2>Acceptable use</h2>
      <p>Don&apos;t scrape, resell or republish Pro research in bulk, try to get around the paywall, or interfere with the site.</p>
      <h2>Changes</h2>
      <p>We may update these terms or Pro&apos;s price. A price change applies from your next renewal, and we&apos;ll tell you before it does.</p>
      <h2>Contact</h2>
      <p>Questions: <Contact />.</p>
    </PolicyPage>
  )
}
