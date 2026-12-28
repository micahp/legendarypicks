import PolicyPage, { Contact, SELLER } from '../components/Legal/PolicyPage'

export default function Privacy() {
  return (
    <PolicyPage title="Privacy policy">
      <p>This explains what Legendary Picks, run by {SELLER}, collects and why.</p>
      <h2>Without an account</h2>
      <p>Your picks, follows and display settings are saved on your device. If site analytics are turned on, Google Analytics records pages viewed and a few events, such as opening a prop chart.</p>
      <h2>With an account</h2>
      <ul>
        <li>You sign in with a one-time code. We keep a keyed fingerprint of your email or phone number to recognize you, not the address itself, plus your display name and your brackets.</li>
        <li>Sign-in codes are sent through our email or text provider.</li>
      </ul>
      <h2>Legendary Pro</h2>
      <ul>
        <li>Stripe collects your payment details and email at checkout and processes the payment. We never see your card number.</li>
        <li>We keep the Stripe customer and subscription identifiers, your plan, its status and when it renews, so we know to unlock Pro.</li>
        <li>Stripe&apos;s use of your data is covered by Stripe&apos;s privacy policy.</li>
      </ul>
      <h2>What we don&apos;t do</h2>
      <p>We don&apos;t sell your information or share it with advertisers.</p>
      <h2>Deleting your data</h2>
      <p>You can delete your account from the app, which removes your brackets and groups. To remove your subscription records too, cancel Pro and write to <Contact />. Stripe keeps payment records as the law requires.</p>
    </PolicyPage>
  )
}
