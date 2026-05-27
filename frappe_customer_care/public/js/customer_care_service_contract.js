frappe.ui.form.on("Customer Care Service Contract", {
  refresh(frm) {
    if (frm.doc.__islocal) {
      return;
    }

    frm.add_custom_button(__("Attach Contract"), () => {
      new frappe.ui.FileUploader({
        doctype: frm.doctype,
        docname: frm.doc.name,
        folder: "Home/Attachments",
        on_success(file) {
          frm.set_value("contract_file", file.file_url);
          frm.save();
        },
      });
    });

    if (frm.doc.contract_file) {
      frm.add_custom_button(__("Open Contract"), () => {
        window.open(frm.doc.contract_file, "_blank");
      });
    }
  },

  start_date(frm) {
    updateContractDates(frm);
  },

  end_date(frm) {
    updateContractDates(frm);
  },

  renewal_notice_days(frm) {
    updateContractDates(frm);
  },

  review_every_days(frm) {
    updateContractDates(frm);
  },
});

function updateContractDates(frm) {
  if (frm.doc.end_date && frm.doc.renewal_notice_days) {
    frm.set_value("renewal_notice_date", frappe.datetime.add_days(frm.doc.end_date, -frm.doc.renewal_notice_days));
  }
  if (frm.doc.start_date && frm.doc.review_every_days) {
    frm.set_value("next_review_date", frappe.datetime.add_days(frm.doc.start_date, frm.doc.review_every_days));
  }
}

