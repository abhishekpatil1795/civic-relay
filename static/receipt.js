$("trackingForm").onsubmit = async event => {
  event.preventDefault();
  const result = $("trackingResult");
  result.textContent = "Checking status…";
  try {
    const response = await fetch("/track", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({tracking_id:$("trackingCode").value.trim()}),
      signal:AbortSignal.timeout(10000)
    });
    if (!response.ok) throw Error(response.status === 404 || response.status === 422 ?
      "No matching report. Check the full tracking code." : "Service unavailable. Try again.");
    const data = await response.json();
    result.textContent = data.status + " · " + (data.category || "Awaiting classification");
  } catch (error) { result.textContent = error.message; }
};
async function uploadPhoto(id,file) {
  const response=await fetch("/cases/"+id+"/photo",{
    method:"PUT", body:file, headers:{Authorization:"Bearer "+key,"Content-Type":file.type},
    signal:AbortSignal.timeout(20000)
  });
  if(!response.ok) throw Error(({413:"Image too large. Use a smaller image.",415:"Choose a valid JPEG or PNG.",409:"A photo is already attached."})[response.status] || "Upload failed. Retry from the report.");
}
function checkPhoto(file) {
  if(file && (!["image/jpeg","image/png"].includes(file.type) || file.size>5242880))
    throw Error("Choose a JPEG or PNG up to 5 MB.");
}
function photoInput(){
  return '<label>Photo (optional) <small>JPEG or PNG · 5 MB max</small><input type="file" id="photo" accept="image/png,image/jpeg"></label>';
}
async function attach(id) {
  const file=$("photo").files[0];
  if(!file) throw Error("Choose a photo first.");
  checkPhoto(file);
  await uploadPhoto(id,file);
  $("modal").close();
  await show(id);
}
async function viewPhoto(id) {
  const image=$("attachment");
  const r=await fetch("/cases/"+id+"/photo",{headers:{Authorization:"Bearer "+key},signal:AbortSignal.timeout(12000)});
  if(!r.ok) throw Error("Photo unavailable.");
  const url=URL.createObjectURL(await r.blob());
  image.onload=image.onerror=()=>URL.revokeObjectURL(url);
  image.src=url;
}
