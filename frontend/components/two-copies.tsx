/** The picture on the first page: the same bill on both sides, and the amount that differs. */

type CopyProps = { title: string; colour: string; price: string; tax: string; total: string; wrong?: boolean };

function Copy({ title, colour, price, tax, total, wrong }: CopyProps) {
  const amount = (value: string) => (
    <span className="relative inline-block">
      {value}
      {wrong && (
        <svg viewBox="0 0 120 44" preserveAspectRatio="none" aria-hidden
          className="absolute -inset-x-4 -inset-y-2 h-[calc(100%+1rem)] w-[calc(100%+2rem)] overflow-visible">
          <path d="M96 8C70-2 14 2 6 20c-7 17 42 23 74 18 30-5 42-19 28-28C98 3 72 3 56 6"
            fill="none" stroke="var(--color-stamp)" strokeWidth="3" strokeLinecap="round" vectorEffect="non-scaling-stroke" />
        </svg>
      )}
    </span>
  );
  return (
    <div className={`torn px-5 py-9 sm:px-8 ${colour}`}>
      <p className="font-semibold">{title}</p>
      <p className="wide mt-4 text-xl sm:text-2xl">Example Pipes</p>
      <p className="text-carbon-soft">Bill EP/26-27/0455</p>
      <dl className="numbers mt-5 grid grid-cols-[1fr_auto] gap-y-2 border-t-2 border-carbon pt-4 text-lg">
        <dt>Price</dt><dd className="text-right font-semibold">{amount(price)}</dd>
        <dt>GST 18%</dt><dd className="text-right font-semibold">{tax}</dd>
        <dt className="border-t border-carbon/30 pt-2">Total</dt>
        <dd className="border-t border-carbon/30 pt-2 text-right font-semibold">{total}</dd>
      </dl>
    </div>
  );
}

export function TwoCopies() {
  return (
    <figure>
      <div className="grid drop-shadow-[0_14px_22px_rgb(90_20_45/0.22)] sm:grid-cols-2">
        <Copy title="Your bill" colour="bg-white-copy" price="₹64,000" tax="₹11,520" total="₹75,520" />
        <Copy title="What the supplier reported" colour="bg-[#ffb9c6]" price="₹46,000" tax="₹8,280" total="₹54,280" wrong />
      </div>
      <figcaption className="mt-5 text-lg">
        Two digits swapped by the supplier. <strong>₹3,240 of tax credit is at risk</strong> until they correct it.
      </figcaption>
    </figure>
  );
}
