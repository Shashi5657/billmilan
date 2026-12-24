import Image from "next/image";
import Link from "next/link";
import { SiteFooter, SiteHeader } from "@/components/site-header";
import { TwoCopies } from "@/components/two-copies";

const STEPS = [
  { title: "Take photos of your bills", text: "AI copies the text. If the amounts don't add up or a GST number has a mistake, you check that bill yourself." },
  { title: "Add your GSTR-2B file", text: "This is the government's list of the bills that your suppliers reported. You download it from the GST portal." },
  { title: "See what is missing", text: "Every difference is shown with its reason and its amount, and a message to the supplier is ready for WhatsApp." },
];

export default function Home() {
  return (
    <>
      <SiteHeader>
        <Link className="link" href="/check">Check my bills</Link>
      </SiteHeader>
      <main>
        <section className="bg-pink-copy">
          <div className="gutter grid items-center gap-12 py-12 lg:grid-cols-[1fr_1.15fr] lg:py-20">
            <div>
              <h1 className="text-[2.6rem] sm:text-6xl">Did your supplier report your bill?</h1>
              <p className="mt-5 max-w-[46ch] text-xl">
                You can normally claim the GST you paid only if your supplier reported the bill. BillMilan compares
                your purchase bills with GSTR-2B and finds the ones that are missing or wrong.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <Link className="button" href="/sample">Try the sample shop</Link>
                <Link className="button-plain" href="/check">Check my bills</Link>
              </div>
              <p className="mt-4 text-carbon-soft">The sample shop needs no account. Its bills are invented.</p>
            </div>
            <TwoCopies />
          </div>
        </section>

        <section className="gutter grid items-start gap-10 py-14 lg:grid-cols-[1.15fr_1fr] lg:py-20">
          <div>
            <h2 className="text-3xl sm:text-4xl">Three steps, once a month</h2>
            <ol className="mt-8 border-t-2 border-carbon">
              {STEPS.map((step, index) => (
                <li key={step.title} className="grid grid-cols-[3rem_1fr] border-b border-rule py-6 sm:grid-cols-[5rem_1fr]">
                  <span className="wide text-4xl text-stamp" aria-hidden>{index + 1}</span>
                  <div>
                    <h3 className="text-xl">{step.title}</h3>
                    <p className="mt-2 max-w-[56ch]">{step.text}</p>
                  </div>
                </li>
              ))}
            </ol>
          </div>
          <figure>
            <Image src="/sample-bill.jpg" alt="A tilted photo of an invented bill, handwritten in blue ink" width={900} height={778} className="w-full rounded-md" />
            <figcaption className="mt-3 text-carbon-soft">One of the sample photos. AI read every value on this one correctly.</figcaption>
          </figure>
        </section>

        <section className="bg-yellow-copy">
          <div className="gutter grid gap-x-14 gap-y-8 py-14 md:grid-cols-3">
            <h2 className="text-3xl sm:text-4xl">Good to know before you start</h2>
            <p><strong>AI only copies the text.</strong> Normal code does all the calculations and the matching, so the same bills always give the same result.</p>
            <p><strong>You can delete everything.</strong> Your bills are saved in your account, and only your account can open them. Each photo is sent to an AI company to be read, and we delete it after 60 days.</p>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
